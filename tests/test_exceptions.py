from datetime import date

import pytest

from library.exceptions import (
    AlreadyBorrowedError,
    BookNotFoundError,
    InvalidDateError,
    LibraryError,
    LoanLimitExceededError,
    LoanNotFoundError,
    MemberNotFoundError,
    NoCopiesAvailableError,
    NotFoundError,
    RuleViolationError,
    ValidationError,
)


@pytest.mark.parametrize(
    ("exception_class", "parent_class"),
    [
        (ValidationError, LibraryError),
        (NotFoundError, LibraryError),
        (BookNotFoundError, NotFoundError),
        (MemberNotFoundError, NotFoundError),
        (RuleViolationError, LibraryError),
        (NoCopiesAvailableError, RuleViolationError),
        (LoanLimitExceededError, RuleViolationError),
        (AlreadyBorrowedError, RuleViolationError),
        (LoanNotFoundError, RuleViolationError),
        (InvalidDateError, LibraryError),
    ],
)
def test_exception_hierarchy(exception_class, parent_class):
    assert issubclass(exception_class, parent_class)
    assert issubclass(exception_class, LibraryError)


@pytest.mark.parametrize(
    ("error", "attributes", "message"),
    [
        (
            ValidationError("title", "is required"),
            {"field": "title", "reason": "is required"},
            "title: is required",
        ),
        (
            BookNotFoundError(12),
            {"book_id": 12},
            "book 12 not found",
        ),
        (
            MemberNotFoundError(34),
            {"member_id": 34},
            "member 34 not found",
        ),
        (
            NoCopiesAvailableError(56),
            {"book_id": 56},
            "no copies of book 56 are available",
        ),
        (
            LoanLimitExceededError(78, 3),
            {"member_id": 78, "limit": 3},
            "member 78 already has 3 active loans (limit 3)",
        ),
        (
            AlreadyBorrowedError(90, 12),
            {"member_id": 90, "book_id": 12},
            "member 90 already has book 12 on loan",
        ),
        (
            LoanNotFoundError(34, 56),
            {"member_id": 34, "book_id": 56},
            "member 34 has no active loan for book 56",
        ),
        (
            InvalidDateError(date(2024, 1, 2), date(2024, 1, 1)),
            {
                "borrowed_on": date(2024, 1, 2),
                "returned_on": date(2024, 1, 1),
            },
            "returned_on 2024-01-01 is before borrowed_on 2024-01-02",
        ),
    ],
)
def test_exception_attributes_and_messages(error, attributes, message):
    for attribute, value in attributes.items():
        assert getattr(error, attribute) == value
    assert str(error) == message
