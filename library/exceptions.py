from datetime import date


class LibraryError(Exception):
    """Raised for errors from the library system."""


class ValidationError(LibraryError):
    """Raised when input fails validation."""

    def __init__(self, field: str, reason: str) -> None:
        self.field = field
        self.reason = reason
        super().__init__(f"{field}: {reason}")


class NotFoundError(LibraryError):
    """Raised when a requested library entity does not exist."""


class BookNotFoundError(NotFoundError):
    """Raised when the requested book does not exist."""

    def __init__(self, book_id: int) -> None:
        self.book_id = book_id
        super().__init__(f"book {book_id} not found")


class MemberNotFoundError(NotFoundError):
    """Raised when the requested member does not exist."""

    def __init__(self, member_id: int) -> None:
        self.member_id = member_id
        super().__init__(f"member {member_id} not found")


class RuleViolationError(LibraryError):
    """Raised when an operation violates a library rule."""


class NoCopiesAvailableError(RuleViolationError):
    """Raised when no copies of a book are available."""

    def __init__(self, book_id: int) -> None:
        self.book_id = book_id
        super().__init__(f"no copies of book {book_id} are available")


class LoanLimitExceededError(RuleViolationError):
    """Raised when a member exceeds the active-loan limit."""

    def __init__(self, member_id: int, limit: int) -> None:
        self.member_id = member_id
        self.limit = limit
        super().__init__(
            f"member {member_id} already has {limit} active loans (limit {limit})"
        )


class AlreadyBorrowedError(RuleViolationError):
    """Raised when a member already has the book on loan."""

    def __init__(self, member_id: int, book_id: int) -> None:
        self.member_id = member_id
        self.book_id = book_id
        super().__init__(f"member {member_id} already has book {book_id} on loan")


class LoanNotFoundError(RuleViolationError):
    """Raised when a member has no active loan for the book."""

    def __init__(self, member_id: int, book_id: int) -> None:
        self.member_id = member_id
        self.book_id = book_id
        super().__init__(f"member {member_id} has no active loan for book {book_id}")


class InvalidDateError(LibraryError):
    """Raised when a return date is before its borrow date."""

    def __init__(self, borrowed_on: date, returned_on: date) -> None:
        self.borrowed_on = borrowed_on
        self.returned_on = returned_on
        super().__init__(
            f"returned_on {returned_on} is before borrowed_on {borrowed_on}"
        )
