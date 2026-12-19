from datetime import date
from queue import Queue
from threading import Barrier, Thread

import pytest

from library.exceptions import (
    AlreadyBorrowedError,
    InvalidDateError,
    LoanNotFoundError,
    ValidationError,
)
from library.models import Book, Loan, Member
from library.repository import InMemoryRepository


@pytest.fixture
def repository():
    return InMemoryRepository()


def test_ids_start_at_one_and_increment(repository):
    book_1 = repository.add_book(Book.create("Dune", "Frank Herbert", 1))
    book_2 = repository.add_book(Book.create("Foundation", "Isaac Asimov", 1))
    member_1 = repository.add_member(Member.create("Paul"))
    member_2 = repository.add_member(Member.create("Hari"))
    loan_1 = repository.add_loan(Loan.create(member_1.id, book_1.id, date(2024, 1, 1)))
    loan_2 = repository.add_loan(Loan.create(member_1.id, book_2.id, date(2024, 1, 1)))

    assert (book_1.id, book_2.id) == (1, 2)
    assert (member_1.id, member_2.id) == (1, 2)
    assert (loan_1.id, loan_2.id) == (1, 2)


def test_get_unknown_returns_none(repository):
    assert repository.get_book(999) is None
    assert repository.get_member(999) is None


def test_add_loan_appears_in_both_indexes(repository):
    member = repository.add_member(Member.create("Paul"))
    book = repository.add_book(Book.create("Dune", "Frank Herbert", 1))
    loan = repository.add_loan(Loan.create(member.id, book.id, date(2024, 1, 1)))

    assert repository.find_active_loan(member.id, book.id) == loan
    assert repository.active_loan_count_for_book(book.id) == 1
    assert repository.active_loans_for_member(member.id) == [loan]


def test_duplicate_active_loan_rejected(repository):
    repository.add_loan(Loan.create(1, 2, date(2024, 1, 1)))

    with pytest.raises(AlreadyBorrowedError) as exc_info:
        repository.add_loan(Loan.create(1, 2, date(2024, 1, 2)))

    assert exc_info.value.member_id == 1
    assert exc_info.value.book_id == 2


def test_add_returned_loan_rejected(repository):
    returned_loan = Loan(
        1,
        2,
        date(2024, 1, 1),
        returned_on=date(2024, 1, 15),
    )

    with pytest.raises(ValidationError) as exc_info:
        repository.add_loan(returned_loan)

    assert exc_info.value.field == "returned_on"
    assert repository.find_active_loan(1, 2) is None
    assert repository.active_loan_count_for_book(2) == 0


def test_mark_returned_moves_loan_to_history(repository):
    loan = repository.add_loan(Loan.create(1, 2, date(2024, 1, 1)))

    returned_loan = repository.mark_returned(1, 2, date(2024, 1, 15))

    assert returned_loan.returned_on == date(2024, 1, 15)
    assert repository.find_active_loan(1, 2) is None
    assert repository.active_loan_count_for_book(2) == 0
    assert repository._history == [returned_loan]
    assert loan.is_active


def test_mark_returned_unknown_loan_rejected(repository):
    with pytest.raises(LoanNotFoundError):
        repository.mark_returned(1, 2, date(2024, 1, 15))


def test_failed_return_leaves_state_unchanged(repository):
    loan = repository.add_loan(Loan.create(1, 2, date(2024, 1, 2)))

    with pytest.raises(InvalidDateError):
        repository.mark_returned(1, 2, date(2024, 1, 1))

    assert repository.find_active_loan(1, 2) == loan
    assert repository.active_loan_count_for_book(2) == 1
    assert repository._history == []


def test_same_book_can_be_borrowed_again_after_return(repository):
    loan = repository.add_loan(Loan.create(1, 2, date(2024, 1, 1)))
    repository.mark_returned(1, 2, date(2024, 1, 15))

    next_loan = repository.add_loan(Loan.create(1, 2, date(2024, 1, 16)))

    assert next_loan.id == loan.id + 1
    assert repository.find_active_loan(1, 2) == next_loan


def test_returned_lists_are_copies(repository):
    repository.add_loan(Loan.create(1, 2, date(2024, 1, 1)))
    loans = repository.active_loans_for_member(1)

    loans.clear()

    assert len(repository.active_loans_for_member(1)) == 1


def test_concurrent_add_book_ids_unique(repository):
    barrier = Barrier(50, timeout=5)
    ids = Queue()
    errors = Queue()

    def add_book(index):
        try:
            barrier.wait()
            book = repository.add_book(Book.create(f"Book {index}", "Author", 1))
            ids.put(book.id)
        except Exception as error:
            errors.put(error)

    threads = [Thread(target=add_book, args=(index,)) for index in range(50)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=5)

    assert all(not thread.is_alive() for thread in threads)
    if not errors.empty():
        raise errors.get_nowait()
    assert {ids.get_nowait() for _ in range(ids.qsize())} == set(range(1, 51))
