"""In-memory storage with atomic methods and service-owned multi-step locking.

Each method is atomic because of the internal lock. Multi-step sequences
(check, then write) are the service's job, using per-member and per-book
locks. Lock order is always service locks first, then the repository lock;
the repository never calls back into the service. The duplicate guard is a
safety net, like a database unique constraint.
Lock is not re-entrant: public methods must not call each other while holding it.
"""

from abc import ABC, abstractmethod
from dataclasses import replace
from datetime import date
from itertools import count
from threading import Lock

from library.exceptions import (
    AlreadyBorrowedError,
    LoanNotFoundError,
    ValidationError,
)
from library.models import Book, Loan, Member


class Repository(ABC):
    """Storage interface. Implementations must make each method atomic."""

    @abstractmethod
    def add_book(self, book: Book) -> Book:
        """Store a book and return it with its id assigned."""

    @abstractmethod
    def get_book(self, book_id: int) -> Book | None:
        """Return a book by id, or None if it is unknown."""

    @abstractmethod
    def add_member(self, member: Member) -> Member:
        """Store a member and return it with its id assigned."""

    @abstractmethod
    def get_member(self, member_id: int) -> Member | None:
        """Return a member by id, or None if it is unknown."""

    @abstractmethod
    def add_loan(self, loan: Loan) -> Loan:
        """Store an active loan; raise ValidationError if it is already returned, or AlreadyBorrowedError if it is already active."""

    @abstractmethod
    def find_active_loan(self, member_id: int, book_id: int) -> Loan | None:
        """Return the matching active loan, or None if there is none."""

    @abstractmethod
    def active_loans_for_member(self, member_id: int) -> list[Loan]:
        """Return a new list of the member's active loans."""

    @abstractmethod
    def active_loan_count_for_book(self, book_id: int) -> int:
        """Return the number of active loans for a book."""

    @abstractmethod
    def mark_returned(
        self, member_id: int, book_id: int, returned_on: date
    ) -> Loan:
        """Return the active loan, removing it from active indexes and saving history."""


class InMemoryRepository(Repository):
    def __init__(self) -> None:
        self._books: dict[int, Book] = {}
        self._members: dict[int, Member] = {}
        self._active_by_member: dict[int, dict[int, Loan]] = {}
        self._active_by_book: dict[int, dict[int, Loan]] = {}
        self._history: list[Loan] = []
        self._book_ids = count(1)
        self._member_ids = count(1)
        self._loan_ids = count(1)
        self._lock = Lock()

    def add_book(self, book: Book) -> Book:
        with self._lock:
            book_id = next(self._book_ids)
            stored_book = replace(book, id=book_id)
            self._books[book_id] = stored_book
            return stored_book

    def get_book(self, book_id: int) -> Book | None:
        with self._lock:
            return self._books.get(book_id)

    def add_member(self, member: Member) -> Member:
        with self._lock:
            member_id = next(self._member_ids)
            stored_member = replace(member, id=member_id)
            self._members[member_id] = stored_member
            return stored_member

    def get_member(self, member_id: int) -> Member | None:
        with self._lock:
            return self._members.get(member_id)

    def add_loan(self, loan: Loan) -> Loan:
        with self._lock:
            if not loan.is_active:
                raise ValidationError("returned_on", "a new loan must be active")
            member_loans = self._active_by_member.get(loan.member_id)
            if member_loans is not None and loan.book_id in member_loans:
                raise AlreadyBorrowedError(loan.member_id, loan.book_id)

            loan_id = next(self._loan_ids)
            stored_loan = replace(loan, id=loan_id)
            self._active_by_member.setdefault(loan.member_id, {})[
                loan.book_id
            ] = stored_loan
            self._active_by_book.setdefault(loan.book_id, {})[
                loan.member_id
            ] = stored_loan
            return stored_loan

    def find_active_loan(self, member_id: int, book_id: int) -> Loan | None:
        with self._lock:
            return self._active_by_member.get(member_id, {}).get(book_id)

    def active_loans_for_member(self, member_id: int) -> list[Loan]:
        with self._lock:
            return list(self._active_by_member.get(member_id, {}).values())

    def active_loan_count_for_book(self, book_id: int) -> int:
        with self._lock:
            return len(self._active_by_book.get(book_id, {}))

    def mark_returned(
        self, member_id: int, book_id: int, returned_on: date
    ) -> Loan:
        with self._lock:
            loan = self._active_by_member.get(member_id, {}).get(book_id)
            if loan is None:
                raise LoanNotFoundError(member_id, book_id)

            returned_loan = loan.mark_returned(returned_on)
            del self._active_by_member[member_id][book_id]
            del self._active_by_book[book_id][member_id]
            if not self._active_by_member[member_id]:
                del self._active_by_member[member_id]
            if not self._active_by_book[book_id]:
                del self._active_by_book[book_id]
            self._history.append(returned_loan)
            return returned_loan
