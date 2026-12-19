import random
import sys
import time
from collections.abc import Callable
from datetime import date
from queue import Empty, Queue
from threading import Barrier, Thread

import pytest

from library.exceptions import (
    AlreadyBorrowedError,
    LibraryError,
    LoanLimitExceededError,
    LoanNotFoundError,
    NoCopiesAvailableError,
)
from library.service import LibraryService


@pytest.fixture
def small_thread_switch_interval():
    old_interval = sys.getswitchinterval()
    sys.setswitchinterval(1e-6)
    try:
        yield
    finally:
        sys.setswitchinterval(old_interval)


def make_racy_service() -> LibraryService:
    service = LibraryService()
    service._pause_before_write = lambda: time.sleep(0)
    return service


def run_concurrently(
    n: int, target: Callable[[int], object]
) -> tuple[list[object], list[Exception]]:
    barrier = Barrier(n, timeout=5)
    results: Queue[object] = Queue()
    errors: Queue[Exception] = Queue()

    def run(index: int) -> None:
        try:
            barrier.wait()
            results.put(target(index))
        except Exception as error:
            errors.put(error)

    threads = [Thread(target=run, args=(index,)) for index in range(n)]
    for thread in threads:
        thread.start()

    deadline = time.monotonic() + 10
    for thread in threads:
        thread.join(timeout=max(0, deadline - time.monotonic()))

    alive_threads = [thread for thread in threads if thread.is_alive()]
    assert not alive_threads, f"{len(alive_threads)} threads are still alive"

    result_values = []
    while True:
        try:
            result_values.append(results.get_nowait())
        except Empty:
            break

    error_values = []
    while True:
        try:
            error_values.append(errors.get_nowait())
        except Empty:
            break

    return result_values, error_values


def test_last_copy_exactly_one_winner(small_thread_switch_interval):
    for iteration in range(20):
        service = make_racy_service()
        book_id = service.add_book("Dune", "Frank Herbert", 1)
        member_ids = [
            service.add_member(f"Member {index}") for index in range(50)
        ]
        results, errors = run_concurrently(
            50,
            lambda index, service=service, member_ids=member_ids, book_id=book_id:
                service.borrow(member_ids[index], book_id, date(2024, 1, 1)),
        )
        assert len(results) == 1, f"iteration {iteration}: {len(results)} winners"
        assert len(errors) == 49, (
            f"iteration {iteration}: {len(errors)} errors: {errors!r}"
        )
        unexpected_errors = [
            error for error in errors if not isinstance(error, NoCopiesAvailableError)
        ]
        assert not unexpected_errors, (
            f"iteration {iteration}: unexpected errors {unexpected_errors!r}"
        )
        available_copies = service.available_copies(book_id)
        assert available_copies == 0, (
            f"iteration {iteration}: available_copies={available_copies}"
        )


def test_loan_limit_under_concurrency(small_thread_switch_interval):
    for iteration in range(20):
        service = make_racy_service()
        member_id = service.add_member("Paul")
        book_ids = [
            service.add_book(f"Book {index}", "Author", 1) for index in range(10)
        ]
        results, errors = run_concurrently(
            10,
            lambda index, service=service, member_id=member_id, book_ids=book_ids:
                service.borrow(member_id, book_ids[index], date(2024, 1, 1)),
        )
        assert len(results) == 3, (
            f"iteration {iteration}: {len(results)} winners"
        )
        assert len(errors) == 7, (
            f"iteration {iteration}: {len(errors)} errors: {errors!r}"
        )
        unexpected_errors = [
            error for error in errors if not isinstance(error, LoanLimitExceededError)
        ]
        assert not unexpected_errors, (
            f"iteration {iteration}: unexpected errors {unexpected_errors!r}"
        )
        active_loans = len(service.loans_for(member_id))
        assert active_loans == 3, (
            f"iteration {iteration}: {active_loans} active loans"
        )


def test_duplicate_borrow_under_concurrency(small_thread_switch_interval):
    # The repository's atomic duplicate guard makes this race safe without service locks.
    for iteration in range(20):
        service = make_racy_service()
        member_id = service.add_member("Paul")
        book_id = service.add_book("Dune", "Frank Herbert", 10)
        results, errors = run_concurrently(
            10,
            lambda _, service=service, member_id=member_id, book_id=book_id:
                service.borrow(member_id, book_id, date(2024, 1, 1)),
        )
        assert len(results) == 1, f"iteration {iteration}: {len(results)} winners"
        assert len(errors) == 9, (
            f"iteration {iteration}: {len(errors)} errors: {errors!r}"
        )
        unexpected_errors = [
            error for error in errors if not isinstance(error, AlreadyBorrowedError)
        ]
        assert not unexpected_errors, (
            f"iteration {iteration}: unexpected errors {unexpected_errors!r}"
        )
        available_copies = service.available_copies(book_id)
        assert available_copies == 9, (
            f"iteration {iteration}: available_copies={available_copies}"
        )


def test_concurrent_double_return_exactly_one_succeeds(
    small_thread_switch_interval,
):
    for iteration in range(20):
        service = make_racy_service()
        member_id = service.add_member("Paul")
        book_id = service.add_book("Dune", "Frank Herbert", 1)
        service.borrow(member_id, book_id, date(2024, 1, 1))

        results, errors = run_concurrently(
            10,
            lambda _, service=service, member_id=member_id, book_id=book_id:
                service.return_book(member_id, book_id, date(2024, 1, 15)),
        )
        assert len(results) == 1, (
            f"iteration {iteration}: return results {results!r}"
        )
        assert type(results[0]) is int, (
            f"iteration {iteration}: return result {results[0]!r}"
        )
        assert results[0] == 0, f"iteration {iteration}: fee {results[0]!r}"
        assert len(errors) == 9, (
            f"iteration {iteration}: {len(errors)} errors: {errors!r}"
        )
        unexpected_errors = [
            error for error in errors if not isinstance(error, LoanNotFoundError)
        ]
        assert not unexpected_errors, (
            f"iteration {iteration}: unexpected errors {unexpected_errors!r}"
        )
        available_copies = service.available_copies(book_id)
        assert available_copies == 1, (
            f"iteration {iteration}: available_copies={available_copies}"
        )


def test_return_then_borrow_last_copy(small_thread_switch_interval):
    for iteration in range(20):
        service = make_racy_service()
        book_id = service.add_book("Dune", "Frank Herbert", 1)
        member_ids = [
            service.add_member(f"Member {index}") for index in range(11)
        ]
        service.borrow(member_ids[0], book_id, date(2024, 1, 1))

        def return_or_borrow(
            index: int, service=service, member_ids=member_ids, book_id=book_id
        ) -> tuple[str, int]:
            if index == 0:
                return (
                    "return",
                    service.return_book(member_ids[0], book_id, date(2024, 1, 15)),
                )
            return (
                "borrow",
                service.borrow(member_ids[index], book_id, date(2024, 1, 15)),
            )

        results, errors = run_concurrently(11, return_or_borrow)
        return_results = [result for result in results if result[0] == "return"]
        borrow_results = [result for result in results if result[0] == "borrow"]
        assert len(return_results) == 1, (
            f"iteration {iteration}: return results {return_results!r}"
        )
        assert type(return_results[0][1]) is int, (
            f"iteration {iteration}: return result {return_results[0]!r}"
        )
        borrow_successes = len(borrow_results)
        assert borrow_successes in (0, 1), (
            f"iteration {iteration}: borrow results {borrow_results!r}"
        )
        assert len(results) == 1 + borrow_successes, (
            f"iteration {iteration}: results {results!r}"
        )
        assert len(errors) == 10 - borrow_successes, (
            f"iteration {iteration}: errors {errors!r}"
        )
        unexpected_errors = [
            error for error in errors if not isinstance(error, NoCopiesAvailableError)
        ]
        assert not unexpected_errors, (
            f"iteration {iteration}: unexpected errors {unexpected_errors!r}"
        )
        available_copies = service.available_copies(book_id)
        assert available_copies == 1 - borrow_successes, (
            f"iteration {iteration}: available_copies={available_copies}, "
            f"borrow_successes={borrow_successes}"
        )
        active_loans = sum(
            loan.book_id == book_id
            for member_id in member_ids
            for loan in service.loans_for(member_id)
        )
        assert active_loans <= 1, (
            f"iteration {iteration}: {active_loans} active loans for book {book_id}"
        )


def test_mixed_operations_no_deadlock_and_invariants(
    small_thread_switch_interval,
):
    for iteration in range(20):
        service = LibraryService()
        member_ids = [
            service.add_member(f"Member {index}") for index in range(10)
        ]
        book_ids = [
            service.add_book(f"Book {index}", "Author", 2) for index in range(5)
        ]

        def operate(
            thread_index: int,
            service=service,
            iteration=iteration,
            member_ids=member_ids,
            book_ids=book_ids,
        ) -> int:
            rng = random.Random(iteration * 20 + thread_index)
            for _ in range(50):
                member_id = rng.choice(member_ids)
                book_id = rng.choice(book_ids)
                operation = rng.choice(
                    ("borrow", "return", "available_copies", "loans_for")
                )
                try:
                    if operation == "borrow":
                        service.borrow(member_id, book_id, date(2024, 1, 1))
                    elif operation == "return":
                        service.return_book(member_id, book_id, date(2024, 1, 15))
                    elif operation == "available_copies":
                        service.available_copies(book_id)
                    else:
                        service.loans_for(member_id)
                except LibraryError:
                    pass
            return 50

        results, errors = run_concurrently(20, operate)
        unexpected_errors = [
            error for error in errors if not isinstance(error, LibraryError)
        ]
        assert not unexpected_errors, (
            f"iteration {iteration}: unexpected errors {unexpected_errors!r}"
        )
        assert len(results) == 20, (
            f"iteration {iteration}: {len(results)} threads completed"
        )
        assert all(result == 50 for result in results), (
            f"iteration {iteration}: operation counts {results!r}"
        )
        available_copies = {
            book_id: service.available_copies(book_id) for book_id in book_ids
        }
        assert all(0 <= count <= 2 for count in available_copies.values()), (
            f"iteration {iteration}: available copies {available_copies!r}"
        )
        active_loans = {
            member_id: len(service.loans_for(member_id))
            for member_id in member_ids
        }
        assert all(count <= 3 for count in active_loans.values()), (
            f"iteration {iteration}: active loans {active_loans!r}"
        )
