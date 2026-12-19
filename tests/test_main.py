from main import main


def test_demo_runs(capsys):
    main()
    output = capsys.readouterr().out

    assert "fee: 0 cents" in output
    assert "fee: 150 cents" in output
    assert "NoCopiesAvailableError" in output
    assert "LoanLimitExceededError" in output
    assert "winners: 1, rejected: 19" in output
