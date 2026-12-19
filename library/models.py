from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta

from library.exceptions import InvalidDateError, LoanNotFoundError, ValidationError

MAX_TITLE_LENGTH = 200
MAX_NAME_LENGTH = 100
LOAN_PERIOD_DAYS = 14
LATE_FEE_CENTS_PER_DAY = 25


def _clean_text(field: str, value: object, max_length: int | None = None) -> str:
    if not isinstance(value, str):
        raise ValidationError(field, "must be a string")
    cleaned = value.strip()
    if not cleaned:
        raise ValidationError(field, "must not be blank")
    if max_length is not None and len(cleaned) > max_length:
        raise ValidationError(field, f"must be at most {max_length} characters")
    return cleaned


def _check_date(field: str, value: object) -> date:
    # datetime subclasses date, so reject it explicitly.
    if not isinstance(value, date) or isinstance(value, datetime):
        raise ValidationError(field, "must be a date")
    return value


def _check_int(field: str, value: object) -> int:
    # bool is a subclass of int, so use an exact type check.
    if type(value) is not int:
        raise ValidationError(field, "must be an integer")
    return value


@dataclass(frozen=True)
class Book:
    """Always build a book with Book.create()."""

    title: str
    author: str
    total_copies: int
    id: int | None = None

    @classmethod
    def create(cls, title: object, author: object, total_copies: object) -> Book:
        """Build a book after validating its input."""
        cleaned_title = _clean_text("title", title, MAX_TITLE_LENGTH)
        cleaned_author = _clean_text("author", author)
        total_copies = _check_int("total_copies", total_copies)
        if total_copies < 1:
            raise ValidationError("total_copies", "must be at least 1")
        return cls(cleaned_title, cleaned_author, total_copies)


@dataclass(frozen=True)
class Member:
    """Always build a member with Member.create()."""

    name: str
    id: int | None = None

    @classmethod
    def create(cls, name: object) -> Member:
        """Build a member after validating its input."""
        return cls(_clean_text("name", name, MAX_NAME_LENGTH))


@dataclass(frozen=True)
class Loan:
    """Represents a book loan and its return status."""

    member_id: int
    book_id: int
    borrowed_on: date
    returned_on: date | None = None
    id: int | None = None

    @classmethod
    def create(cls, member_id: object, book_id: object, borrowed_on: object) -> Loan:
        """Build a loan after validating its identifiers and date."""
        return cls(
            _check_int("member_id", member_id),
            _check_int("book_id", book_id),
            _check_date("borrowed_on", borrowed_on),
        )

    @property
    def is_active(self) -> bool:
        return self.returned_on is None

    @property
    def due_date(self) -> date:
        return self.borrowed_on + timedelta(days=LOAN_PERIOD_DAYS)

    def _check_return_date(self, returned_on: object) -> date:
        valid_return_date = _check_date("returned_on", returned_on)
        if valid_return_date < self.borrowed_on:
            raise InvalidDateError(self.borrowed_on, valid_return_date)
        return valid_return_date

    def late_fee_cents(self, returned_on: object) -> int:
        """Calculate the late fee for a valid return date."""
        checked_return_date = self._check_return_date(returned_on)
        return (
            max(0, (checked_return_date - self.due_date).days)
            * LATE_FEE_CENTS_PER_DAY
        )

    def mark_returned(self, returned_on: object) -> Loan:
        """Return a new loan marked with its validated return date."""
        if not self.is_active:
            raise LoanNotFoundError(self.member_id, self.book_id)
        return replace(
            self,
            returned_on=self._check_return_date(returned_on),
        )
