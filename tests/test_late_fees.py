from datetime import date, timedelta

import pytest

from library.exceptions import InvalidDateError
from library.models import Loan


@pytest.mark.parametrize(
    ("days_kept", "expected_fee"),
    [(0, 0), (14, 0), (15, 25), (20, 150)],
)
def test_late_fee_boundaries(days_kept, expected_fee):
    borrowed_on = date(2024, 1, 1)
    loan = Loan.create(1, 2, borrowed_on)
    assert loan.late_fee_cents(borrowed_on + timedelta(days=days_kept)) == expected_fee


def test_return_before_borrow_raises_invalid_date():
    borrowed_on = date(2024, 1, 2)
    returned_on = date(2024, 1, 1)
    loan = Loan.create(1, 2, borrowed_on)

    with pytest.raises(InvalidDateError) as exc_info:
        loan.late_fee_cents(returned_on)

    assert exc_info.value.borrowed_on == borrowed_on
    assert exc_info.value.returned_on == returned_on


def test_due_date_is_14_days_after_borrow():
    borrowed_on = date(2024, 1, 1)
    assert Loan.create(1, 2, borrowed_on).due_date == date(2024, 1, 15)
