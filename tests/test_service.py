from datetime import date, datetime, timedelta

import pytest

from library.exceptions import (
    AlreadyBorrowedError,
    BookNotFoundError,
    InvalidDateError,
    LoanLimitExceededError,
    LoanNotFoundError,
    MemberNotFoundError,
    NoCopiesAvailableError,
    ValidationError,
)
from library.service import LibraryService


@pytest.fixture
def service():
    return LibraryService()


def test_add_book_and_member_return_ids(service):
    assert service.add_book("Dune", "Frank Herbert", 1) == 1
    assert service.add_member("Paul") == 1


def test_borrow_returns_loan_id_and_reduces_available(service):
    member_id = service.add_member("Paul")
    book_id = service.add_book("Dune", "Frank Herbert", 1)

    loan_id = service.borrow(member_id, book_id, date(2024, 1, 1))

    assert loan_id == 1
    assert service.available_copies(book_id) == 0


def test_borrow_fails_when_no_copies(service):
    member_1 = service.add_member("Paul")
    member_2 = service.add_member("Jessica")
    book_id = service.add_book("Dune", "Frank Herbert", 1)
    service.borrow(member_1, book_id, date(2024, 1, 1))

    with pytest.raises(NoCopiesAvailableError):
        service.borrow(member_2, book_id, date(2024, 1, 1))


def test_fourth_loan_rejected(service):
    member_id = service.add_member("Paul")
    book_ids = [
        service.add_book(f"Book {index}", "Author", 1) for index in range(4)
    ]
    for book_id in book_ids[:3]:
        service.borrow(member_id, book_id, date(2024, 1, 1))

    with pytest.raises(LoanLimitExceededError) as exc_info:
        service.borrow(member_id, book_ids[3], date(2024, 1, 1))

    assert exc_info.value.member_id == member_id
    assert exc_info.value.limit == 3


def test_can_borrow_again_after_return(service):
    member_id = service.add_member("Paul")
    book_id = service.add_book("Dune", "Frank Herbert", 1)
    service.borrow(member_id, book_id, date(2024, 1, 1))

    service.return_book(member_id, book_id, date(2024, 1, 15))

    assert service.borrow(member_id, book_id, date(2024, 1, 16)) == 2


def test_same_book_twice_rejected(service):
    member_id = service.add_member("Paul")
    book_id = service.add_book("Dune", "Frank Herbert", 2)
    service.borrow(member_id, book_id, date(2024, 1, 1))

    with pytest.raises(AlreadyBorrowedError):
        service.borrow(member_id, book_id, date(2024, 1, 2))


def test_same_book_after_return_ok(service):
    member_id = service.add_member("Paul")
    book_id = service.add_book("Dune", "Frank Herbert", 1)
    service.borrow(member_id, book_id, date(2024, 1, 1))
    service.return_book(member_id, book_id, date(2024, 1, 15))

    assert service.borrow(member_id, book_id, date(2024, 1, 16)) == 2


def test_return_without_loan_rejected(service):
    member_id = service.add_member("Paul")
    book_id = service.add_book("Dune", "Frank Herbert", 1)

    with pytest.raises(LoanNotFoundError):
        service.return_book(member_id, book_id, date(2024, 1, 1))


def test_double_return_rejected(service):
    member_id = service.add_member("Paul")
    book_id = service.add_book("Dune", "Frank Herbert", 1)
    service.borrow(member_id, book_id, date(2024, 1, 1))
    service.return_book(member_id, book_id, date(2024, 1, 15))

    with pytest.raises(LoanNotFoundError):
        service.return_book(member_id, book_id, date(2024, 1, 16))


def test_return_fee_through_service(service):
    member_id = service.add_member("Paul")
    book_id = service.add_book("Dune", "Frank Herbert", 1)
    borrowed_on = date(2024, 1, 1)

    service.borrow(member_id, book_id, borrowed_on)

    assert service.return_book(
        member_id, book_id, borrowed_on + timedelta(days=15)
    ) == 25


def test_failed_return_keeps_loan_active(service):
    member_id = service.add_member("Paul")
    book_id = service.add_book("Dune", "Frank Herbert", 2)
    borrowed_on = date(2024, 1, 2)
    service.borrow(member_id, book_id, borrowed_on)
    available_before = service.available_copies(book_id)

    with pytest.raises(InvalidDateError):
        service.return_book(member_id, book_id, borrowed_on - timedelta(days=1))

    active_loans = service.loans_for(member_id)
    assert len(active_loans) == 1
    assert active_loans[0].is_active
    assert service.available_copies(book_id) == available_before


def test_return_other_members_loan_rejected(service):
    member_a = service.add_member("Paul")
    member_b = service.add_member("Jessica")
    book_id = service.add_book("Dune", "Frank Herbert", 1)
    service.borrow(member_a, book_id, date(2024, 1, 1))
    available_before = service.available_copies(book_id)

    with pytest.raises(LoanNotFoundError):
        service.return_book(member_b, book_id, date(2024, 1, 2))

    active_loans = service.loans_for(member_a)
    assert len(active_loans) == 1
    assert active_loans[0].is_active
    assert service.available_copies(book_id) == available_before


@pytest.mark.parametrize("operation", ["borrow", "return_book", "loans_for"])
def test_unknown_member_rejected(service, operation):
    member_id = 999
    book_id = service.add_book("Dune", "Frank Herbert", 1)

    with pytest.raises(MemberNotFoundError):
        if operation == "borrow":
            service.borrow(member_id, book_id, date(2024, 1, 1))
        elif operation == "return_book":
            service.return_book(member_id, book_id, date(2024, 1, 1))
        else:
            service.loans_for(member_id)


@pytest.mark.parametrize("operation", ["borrow", "return_book", "available_copies"])
def test_unknown_book_rejected(service, operation):
    member_id = service.add_member("Paul")
    book_id = 999

    with pytest.raises(BookNotFoundError):
        if operation == "borrow":
            service.borrow(member_id, book_id, date(2024, 1, 1))
        elif operation == "return_book":
            service.return_book(member_id, book_id, date(2024, 1, 1))
        else:
            service.available_copies(book_id)


@pytest.mark.parametrize(
    ("operation", "field"),
    [
        ("borrow", "member_id"),
        ("borrow", "book_id"),
        ("return_book", "member_id"),
        ("return_book", "book_id"),
        ("available_copies", "book_id"),
        ("loans_for", "member_id"),
    ],
)
def test_bool_id_rejected(service, operation, field):
    member_id = service.add_member("Paul")
    book_id = service.add_book("Dune", "Frank Herbert", 1)
    if operation == "return_book":
        service.borrow(member_id, book_id, date(2024, 1, 1))

    with pytest.raises(ValidationError) as exc_info:
        if operation == "borrow":
            service.borrow(
                True if field == "member_id" else member_id,
                True if field == "book_id" else book_id,
                date(2024, 1, 1),
            )
        elif operation == "return_book":
            service.return_book(
                True if field == "member_id" else member_id,
                True if field == "book_id" else book_id,
                date(2024, 1, 2),
            )
        elif operation == "available_copies":
            service.available_copies(True)
        else:
            service.loans_for(True)

    assert exc_info.value.field == field


def test_borrow_check_order(service):
    with pytest.raises(ValidationError) as exc_info:
        service.borrow("x", 999, date(2024, 1, 1))
    assert exc_info.value.field == "member_id"

    with pytest.raises(MemberNotFoundError):
        service.borrow(999, 999, date(2024, 1, 1))

    member_id = service.add_member("Paul")
    other_member_id = service.add_member("Jessica")
    book_ids = [
        service.add_book(f"Book {index}", "Author", 1) for index in range(4)
    ]
    for book_id in book_ids[:3]:
        service.borrow(member_id, book_id, date(2024, 1, 1))
    service.borrow(other_member_id, book_ids[3], date(2024, 1, 1))

    with pytest.raises(AlreadyBorrowedError):
        service.borrow(member_id, book_ids[0], date(2024, 1, 2))
    with pytest.raises(LoanLimitExceededError):
        service.borrow(member_id, book_ids[3], date(2024, 1, 2))


def test_return_check_order(service):
    with pytest.raises(ValidationError) as exc_info:
        service.return_book("x", 999, date(2024, 1, 1))
    assert exc_info.value.field == "member_id"

    with pytest.raises(MemberNotFoundError):
        service.return_book(999, 999, date(2024, 1, 1))

    member_id = service.add_member("Paul")
    with pytest.raises(BookNotFoundError):
        service.return_book(member_id, 999, date(2024, 1, 1))

    book_id = service.add_book("Dune", "Frank Herbert", 1)
    with pytest.raises(LoanNotFoundError):
        service.return_book(member_id, book_id, date(1900, 1, 1))


@pytest.mark.parametrize(
    ("operation", "field"),
    [("borrow", "borrowed_on"), ("return_book", "returned_on")],
)
def test_service_rejects_datetime(service, operation, field):
    member_id = service.add_member("Paul")
    book_id = service.add_book("Dune", "Frank Herbert", 1)
    if operation == "return_book":
        service.borrow(member_id, book_id, date(2024, 1, 1))

    with pytest.raises(ValidationError) as exc_info:
        if operation == "borrow":
            service.borrow(member_id, book_id, datetime(2024, 1, 1))
        else:
            service.return_book(member_id, book_id, datetime(2024, 1, 1))

    assert exc_info.value.field == field


def test_loans_for_returns_only_active_loans(service):
    member_id = service.add_member("Paul")
    first_book = service.add_book("Dune", "Frank Herbert", 1)
    second_book = service.add_book("Foundation", "Isaac Asimov", 1)
    service.borrow(member_id, first_book, date(2024, 1, 1))
    service.borrow(member_id, second_book, date(2024, 1, 1))
    service.return_book(member_id, first_book, date(2024, 1, 15))

    active_loans = service.loans_for(member_id)

    assert len(active_loans) == 1
    assert active_loans[0].book_id == second_book
    assert active_loans[0].is_active


def test_loans_for_returns_a_copy(service):
    member_id = service.add_member("Paul")
    book_id = service.add_book("Dune", "Frank Herbert", 1)
    service.borrow(member_id, book_id, date(2024, 1, 1))
    loans = service.loans_for(member_id)

    loans.clear()

    assert len(service.loans_for(member_id)) == 1
