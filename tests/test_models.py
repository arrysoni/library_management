from dataclasses import FrozenInstanceError
from datetime import date, datetime

import pytest

from library.exceptions import InvalidDateError, LoanNotFoundError, ValidationError
from library.models import Book, Loan, Member


@pytest.mark.parametrize("title", ["", "   ", "\n\t"])
def test_title_blank_rejected(title):
    with pytest.raises(ValidationError) as exc_info:
        Book.create(title, "Frank Herbert", 1)
    assert exc_info.value.field == "title"


def test_title_trimmed():
    assert Book.create("  Dune  ", "Frank Herbert", 1).title == "Dune"


def test_title_200_ok_201_rejected():
    assert Book.create(f"  {'a' * 200}  ", "Frank Herbert", 1).title == "a" * 200
    with pytest.raises(ValidationError) as exc_info:
        Book.create("a" * 201, "Frank Herbert", 1)
    assert exc_info.value.field == "title"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("title", None),
        ("title", 123),
        ("author", None),
        ("author", 123),
        ("name", None),
        ("name", 123),
    ],
)
def test_non_string_fields_rejected(field, value):
    with pytest.raises(ValidationError) as exc_info:
        if field == "title":
            Book.create(value, "Frank Herbert", 1)
        elif field == "author":
            Book.create("Dune", value, 1)
        else:
            Member.create(value)
    assert exc_info.value.field == field


def test_author_blank_rejected():
    with pytest.raises(ValidationError) as exc_info:
        Book.create("Dune", " \n\t ", 1)
    assert exc_info.value.field == "author"


@pytest.mark.parametrize("total_copies", [0, -1])
def test_copies_zero_rejected(total_copies):
    with pytest.raises(ValidationError) as exc_info:
        Book.create("Dune", "Frank Herbert", total_copies)
    assert exc_info.value.field == "total_copies"


@pytest.mark.parametrize("total_copies", [True, False])
def test_copies_bool_rejected(total_copies):
    with pytest.raises(ValidationError) as exc_info:
        Book.create("Dune", "Frank Herbert", total_copies)
    assert exc_info.value.field == "total_copies"


def test_copies_float_rejected():
    with pytest.raises(ValidationError) as exc_info:
        Book.create("Dune", "Frank Herbert", 3.0)
    assert exc_info.value.field == "total_copies"


def test_copies_one_ok():
    assert Book.create("Dune", "Frank Herbert", 1).total_copies == 1


@pytest.mark.parametrize("name", ["", "   ", "\n\t"])
def test_name_blank_rejected(name):
    with pytest.raises(ValidationError) as exc_info:
        Member.create(name)
    assert exc_info.value.field == "name"


def test_name_100_ok_101_rejected():
    assert Member.create(f"  {'a' * 100}  ").name == "a" * 100
    with pytest.raises(ValidationError) as exc_info:
        Member.create("a" * 101)
    assert exc_info.value.field == "name"


@pytest.mark.parametrize(
    ("model", "attribute", "value"),
    [
        (Book.create("Dune", "Frank Herbert", 1), "title", "Changed"),
        (Member.create("Paul"), "name", "Changed"),
        (Loan.create(1, 2, date(2024, 1, 1)), "member_id", 3),
    ],
)
def test_models_are_frozen(model, attribute, value):
    with pytest.raises(FrozenInstanceError):
        setattr(model, attribute, value)


def test_loan_rejects_datetime():
    with pytest.raises(ValidationError) as exc_info:
        Loan.create(1, 2, datetime(2024, 1, 1))
    assert exc_info.value.field == "borrowed_on"


def test_mark_returned_sets_date():
    borrowed_on = date(2024, 1, 1)
    returned_on = date(2024, 1, 15)
    loan = Loan.create(1, 2, borrowed_on)

    returned_loan = loan.mark_returned(returned_on)

    assert not returned_loan.is_active
    assert returned_loan.returned_on == returned_on
    assert loan.is_active
    assert loan.returned_on is None


def test_mark_returned_twice_rejected():
    loan = Loan.create(1, 2, date(2024, 1, 1)).mark_returned(date(2024, 1, 15))

    with pytest.raises(LoanNotFoundError) as exc_info:
        loan.mark_returned(date(2024, 1, 16))

    assert exc_info.value.member_id == 1
    assert exc_info.value.book_id == 2


def test_mark_returned_before_borrow_rejected():
    borrowed_on = date(2024, 1, 2)
    returned_on = date(2024, 1, 1)
    loan = Loan.create(1, 2, borrowed_on)

    with pytest.raises(InvalidDateError) as exc_info:
        loan.mark_returned(returned_on)

    assert exc_info.value.borrowed_on == borrowed_on
    assert exc_info.value.returned_on == returned_on


def test_mark_returned_rejects_datetime():
    loan = Loan.create(1, 2, date(2024, 1, 1))

    with pytest.raises(ValidationError) as exc_info:
        loan.mark_returned(datetime(2024, 1, 2))

    assert exc_info.value.field == "returned_on"


@pytest.mark.parametrize("field", ["member_id", "book_id"])
@pytest.mark.parametrize("value", [True, "1", 1.0])
def test_loan_ids_must_be_int(field, value):
    member_id = value if field == "member_id" else 1
    book_id = value if field == "book_id" else 2

    with pytest.raises(ValidationError) as exc_info:
        Loan.create(member_id, book_id, date(2024, 1, 1))

    assert exc_info.value.field == field


def test_mark_returned_on_due_date_ok():
    loan = Loan.create(1, 2, date(2024, 1, 1))

    returned_loan = loan.mark_returned(loan.due_date)

    assert not returned_loan.is_active
    assert returned_loan.returned_on == loan.due_date
