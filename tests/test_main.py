import pytest

from main import format_cents, main


def test_demo_runs(capsys):
    main()
    output = capsys.readouterr().out

    assert "Late fee: $0.00" in output
    assert "Late fee: $1.50" in output
    assert "[NoCopiesAvailableError]" in output
    assert "[LoanLimitExceededError]" in output
    assert "1 person got it. 19 were told no copies were left." in output
    assert "All rules behaved as expected." in output


@pytest.mark.parametrize(
    ("cents", "expected"),
    [(0, "$0.00"), (25, "$0.25"), (150, "$1.50"), (1234, "$12.34")],
)
def test_format_cents(cents: int, expected: str) -> None:
    assert format_cents(cents) == expected
