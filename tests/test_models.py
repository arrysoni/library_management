from dataclasses import FrozenInstanceError
from datetime import date, datetime

import pytest

from library.exceptions import ValidationError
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


@pytest.mark.parametrize("title", [None, 123])
def test_title_not_string_rejected(title):
    with pytest.raises(ValidationError) as exc_info:
        Book.create(title, "Frank Herbert", 1)
    assert exc_info.value.field == "title"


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
