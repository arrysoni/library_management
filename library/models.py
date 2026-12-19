from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta

from library.exceptions import InvalidDateError, ValidationError

MAX_TITLE_LENGTH = 200
MAX_NAME_LENGTH = 100
LOAN_PERIOD_DAYS = 14
LATE_FEE_CENTS_PER_DAY = 25


def _clean_text(field: str, value, max_length: int | None = None) -> str:
    if not isinstance(value, str):
        raise ValidationError(field, "must be a string")
    cleaned = value.strip()
    if not cleaned:
        raise ValidationError(field, "must not be blank")
    if max_length is not None and len(cleaned) > max_length:
        raise ValidationError(field, f"must be at most {max_length} characters")
    return cleaned


def _check_date(field: str, value) -> date:
    if not isinstance(value, date) or isinstance(value, datetime):
        raise ValidationError(field, "must be a date")
    return value


@dataclass(frozen=True)
class Book:
    """Represents a validated book in the library."""

    title: str
    author: str
    total_copies: int
    id: int | None = None

    @classmethod
    def create(cls, title, author, total_copies: int) -> Book:
        cleaned_title = _clean_text("title", title, MAX_TITLE_LENGTH)
        cleaned_author = _clean_text("author", author)
        if type(total_copies) is not int:
            raise ValidationError("total_copies", "must be an integer")
        if total_copies < 1:
            raise ValidationError("total_copies", "must be at least 1")
        return cls(cleaned_title, cleaned_author, total_copies)


@dataclass(frozen=True)
class Member:
    """Represents a validated library member."""

    name: str
    id: int | None = None

    @classmethod
    def create(cls, name) -> Member:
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
    def create(cls, member_id: int, book_id: int, borrowed_on) -> Loan:
        return cls(member_id, book_id, _check_date("borrowed_on", borrowed_on))

    @property
    def is_active(self) -> bool:
        return self.returned_on is None

    @property
    def due_date(self) -> date:
        return self.borrowed_on + timedelta(days=LOAN_PERIOD_DAYS)

    def late_fee_cents(self, returned_on) -> int:
        valid_return_date = _check_date("returned_on", returned_on)
        if valid_return_date < self.borrowed_on:
            raise InvalidDateError(self.borrowed_on, valid_return_date)
        return max(0, (valid_return_date - self.due_date).days) * LATE_FEE_CENTS_PER_DAY

    def mark_returned(self, returned_on) -> Loan:
        return replace(self, returned_on=returned_on)
