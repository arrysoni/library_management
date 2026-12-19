from __future__ import annotations

import threading
from collections.abc import Callable

from library.exceptions import (
    AlreadyBorrowedError,
    BookNotFoundError,
    LoanLimitExceededError,
    MemberNotFoundError,
    NoCopiesAvailableError,
)
from library.models import Book, Loan, Member, check_date, check_int
from library.repository import InMemoryRepository, Repository

MAX_ACTIVE_LOANS = 3


class LibraryService:
    """Thread-safe: per-member and per-book locks make each check-then-write atomic;
    unrelated members and books don't block each other."""

    # 1. Never take the registry lock while holding a member or book lock.
    # 2. Order is member lock -> book lock -> (inside the repository) repository lock.
    # 3. Every check and the write that depends on it happen inside the same with.

    def __init__(self, repository: Repository | None = None) -> None:
        """Initialize the service with an in-memory repository by default."""
        self._repository = repository if repository is not None else InMemoryRepository()
        self._registry_lock = threading.Lock()
        self._member_locks: dict[int, threading.Lock] = {}
        self._book_locks: dict[int, threading.Lock] = {}
        # Test hook: tests replace this to force a thread switch between the checks
        # and the write. No-op in normal use.
        self._pause_before_write: Callable[[], None] = lambda: None

    def add_book(
        self, title: object, author: object, total_copies: object
    ) -> int:
        """Validate and add a book, returning its id."""
        book = Book.create(title, author, total_copies)
        with self._registry_lock:
            stored_book = self._repository.add_book(book)
            if stored_book.id is None:
                raise RuntimeError("repository did not assign a book id")
            self._book_locks[stored_book.id] = threading.Lock()
            return stored_book.id

    def add_member(self, name: object) -> int:
        """Validate and add a member, returning its id."""
        member = Member.create(name)
        with self._registry_lock:
            stored_member = self._repository.add_member(member)
            if stored_member.id is None:
                raise RuntimeError("repository did not assign a member id")
            self._member_locks[stored_member.id] = threading.Lock()
            return stored_member.id

    def borrow(
        self, member_id: object, book_id: object, borrowed_on: object
    ) -> int:
        """Borrow an available book for a member."""
        loan = Loan.create(member_id, book_id, borrowed_on)
        member_lock = self._member_lock(loan.member_id)
        book_lock = self._book_lock(loan.book_id)
        with member_lock, book_lock:
            book = self._require_book(loan.book_id)
            if (
                self._repository.find_active_loan(loan.member_id, loan.book_id)
                is not None
            ):
                raise AlreadyBorrowedError(loan.member_id, loan.book_id)
            if (
                len(self._repository.active_loans_for_member(loan.member_id))
                >= MAX_ACTIVE_LOANS
            ):
                raise LoanLimitExceededError(loan.member_id, MAX_ACTIVE_LOANS)
            if (
                book.total_copies
                - self._repository.active_loan_count_for_book(loan.book_id)
                <= 0
            ):
                raise NoCopiesAvailableError(loan.book_id)
            self._pause_before_write()
            stored_loan = self._repository.add_loan(loan)
            if stored_loan.id is None:
                raise RuntimeError("repository did not assign a loan id")
            return stored_loan.id

    def return_book(
        self, member_id: object, book_id: object, returned_on: object
    ) -> int:
        """Return a borrowed book and report its late fee in cents."""
        member_id = check_int("member_id", member_id)
        book_id = check_int("book_id", book_id)
        returned_on = check_date("returned_on", returned_on)
        member_lock = self._member_lock(member_id)
        book_lock = self._book_lock(book_id)
        with member_lock, book_lock:
            returned_loan = self._repository.mark_returned(
                member_id, book_id, returned_on
            )
            return returned_loan.late_fee_cents(returned_loan.returned_on)

    def available_copies(self, book_id: object) -> int:
        """Return the number of copies currently available."""
        book_id = check_int("book_id", book_id)
        book_lock = self._book_lock(book_id)
        with book_lock:
            book = self._require_book(book_id)
            return book.total_copies - self._repository.active_loan_count_for_book(
                book_id
            )

    def loans_for(self, member_id: object) -> list[Loan]:
        """Return a copy of the member's active loans."""
        member_id = check_int("member_id", member_id)
        member_lock = self._member_lock(member_id)
        with member_lock:
            return self._repository.active_loans_for_member(member_id)

    def _member_lock(self, member_id: int) -> threading.Lock:
        with self._registry_lock:
            lock = self._member_locks.get(member_id)
        if lock is None:
            raise MemberNotFoundError(member_id)
        return lock

    def _book_lock(self, book_id: int) -> threading.Lock:
        with self._registry_lock:
            lock = self._book_locks.get(book_id)
        if lock is None:
            raise BookNotFoundError(book_id)
        return lock

    def _require_book(self, book_id: int) -> Book:
        book = self._repository.get_book(book_id)
        if book is None:
            raise BookNotFoundError(book_id)
        return book
