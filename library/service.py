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
    """Business rules for the library. Not thread-safe yet: per-member and per-book
    locks are added in the next commit."""

    def __init__(self, repository: Repository | None = None) -> None:
        """Initialize the service with an in-memory repository by default."""
        self._repository = repository if repository is not None else InMemoryRepository()
        # Test hook: tests replace this to force a thread switch between the checks and the write. No-op in normal use.
        self._pause_before_write = lambda: None

    def add_book(
        self, title: object, author: object, total_copies: object
    ) -> int:
        """Validate and add a book, returning its id."""
        book = self._repository.add_book(
            Book.create(title, author, total_copies)
        )
        if book.id is None:
            raise RuntimeError("repository did not assign a book id")
        return book.id

    def add_member(self, name: object) -> int:
        """Validate and add a member, returning its id."""
        member = self._repository.add_member(Member.create(name))
        if member.id is None:
            raise RuntimeError("repository did not assign a member id")
        return member.id

    def borrow(
        self, member_id: object, book_id: object, borrowed_on: object
    ) -> int:
        """Borrow an available book for a member."""
        loan = Loan.create(member_id, book_id, borrowed_on)
        self._require_member(loan.member_id)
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
        self._require_member(member_id)
        self._require_book(book_id)
        returned_loan = self._repository.mark_returned(
            member_id, book_id, returned_on
        )
        return returned_loan.late_fee_cents(returned_loan.returned_on)

    def available_copies(self, book_id: object) -> int:
        """Return the number of copies currently available."""
        book_id = check_int("book_id", book_id)
        book = self._require_book(book_id)
        return book.total_copies - self._repository.active_loan_count_for_book(
            book_id
        )

    def loans_for(self, member_id: object) -> list[Loan]:
        """Return a copy of the member's active loans."""
        member_id = check_int("member_id", member_id)
        self._require_member(member_id)
        return self._repository.active_loans_for_member(member_id)

    def _require_member(self, member_id: int) -> Member:
        member = self._repository.get_member(member_id)
        if member is None:
            raise MemberNotFoundError(member_id)
        return member

    def _require_book(self, book_id: int) -> Book:
        book = self._repository.get_book(book_id)
        if book is None:
            raise BookNotFoundError(book_id)
        return book
