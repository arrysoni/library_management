from collections.abc import Callable
from datetime import date
from queue import Queue
from threading import Barrier, BrokenBarrierError, Thread

from library.exceptions import LibraryError, NoCopiesAvailableError
from library.service import LibraryService


def _setup(service: LibraryService) -> tuple[int, int, list[int]]:
    print("=== Setup ===")
    dune_copies, foundation_copies = 1, 2
    dune_id = service.add_book("Dune", "Frank Herbert", dune_copies)
    foundation_id = service.add_book(
        "Foundation", "Isaac Asimov", foundation_copies
    )
    member_ids = [service.add_member(name) for name in ("Paul", "Jessica", "Leto")]
    print(
        f"Books: Dune (id {dune_id}, {dune_copies} copy), "
        f"Foundation (id {foundation_id}, {foundation_copies} copies)"
    )
    print(f"Members: {', '.join(map(str, member_ids))}")
    return dune_id, foundation_id, member_ids


def _show_rejection(action: Callable[..., object], *args: object) -> None:
    try:
        action(*args)
    except LibraryError as error:
        print(f"rejected: {type(error).__name__}: {error}")
    else:
        raise RuntimeError("expected a library rule to reject the operation")


def _borrow_and_return(service: LibraryService, dune_id: int, member_id: int) -> None:
    print("=== Borrow and return ===")
    print(f"Available copies before borrow: {service.available_copies(dune_id)}")
    service.borrow(member_id, dune_id, date(2024, 1, 1))
    print(f"Available copies after borrow: {service.available_copies(dune_id)}")
    print(f"Loans for member {member_id}:")
    for loan in service.loans_for(member_id):
        print(
            f"book {loan.book_id} (borrowed {loan.borrowed_on}, "
            f"due {loan.due_date})"
        )
    fee = service.return_book(member_id, dune_id, date(2024, 1, 15))
    print(f"fee: {fee} cents")
    service.borrow(member_id, dune_id, date(2024, 1, 16))
    fee = service.return_book(member_id, dune_id, date(2024, 2, 5))
    print(f"fee: {fee} cents")


def _rules_in_action(
    service: LibraryService, dune_id: int, foundation_id: int, member_ids: list[int]
) -> None:
    print("=== Rules in action ===")
    member_id, second_member_id, third_member_id = member_ids
    borrowed_on, returned_on = date(2024, 2, 21), date(2024, 3, 6)
    service.borrow(member_id, dune_id, borrowed_on)
    _show_rejection(service.borrow, second_member_id, dune_id, borrowed_on)
    service.return_book(member_id, dune_id, returned_on)
    service.borrow(member_id, foundation_id, borrowed_on)
    _show_rejection(service.borrow, member_id, foundation_id, borrowed_on)
    service.return_book(member_id, foundation_id, returned_on)
    extra_book_ids = [
        service.add_book("Hyperion", "Dan Simmons", 1),
        service.add_book("Neuromancer", "William Gibson", 1),
    ]
    for book_id in (dune_id, foundation_id, extra_book_ids[0]):
        service.borrow(third_member_id, book_id, borrowed_on)
    _show_rejection(service.borrow, third_member_id, extra_book_ids[1], borrowed_on)
    _show_rejection(
        service.return_book, second_member_id, foundation_id, returned_on
    )
    _show_rejection(service.loans_for, 999)
    _show_rejection(service.add_book, "   ", "Author", 1)


def _concurrency() -> None:
    print("=== Concurrency ===")
    service = LibraryService()
    book_id = service.add_book("The Last Copy", "Demo Author", 1)
    member_ids = [service.add_member(f"Member {index}") for index in range(20)]
    barrier = Barrier(20, timeout=5)
    outcomes: Queue[int | LibraryError | BrokenBarrierError] = Queue()

    def borrow_at_once(member_id: int) -> None:
        try:
            barrier.wait()
            outcomes.put(service.borrow(member_id, book_id, date(2024, 1, 1)))
        except (LibraryError, BrokenBarrierError) as error:
            outcomes.put(error)

    threads = [
        Thread(target=borrow_at_once, args=(member_id,)) for member_id in member_ids
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)
    if any(thread.is_alive() for thread in threads):
        raise RuntimeError("concurrency demo did not finish")
    values = [outcomes.get_nowait() for _ in member_ids]
    unexpected_errors = [
        value
        for value in values
        if not isinstance(value, (int, NoCopiesAvailableError))
    ]
    if unexpected_errors:
        raise RuntimeError(f"unexpected concurrency errors: {unexpected_errors!r}")
    rejected = sum(isinstance(value, NoCopiesAvailableError) for value in values)
    winners = len(values) - rejected
    if winners != 1 or rejected != 19:
        raise RuntimeError(f"unexpected result: {winners} winners, {rejected} rejected")
    print(f"winners: {winners}, rejected: {rejected} (NoCopiesAvailableError)")


def main() -> None:
    service = LibraryService()
    dune_id, foundation_id, member_ids = _setup(service)
    _borrow_and_return(service, dune_id, member_ids[0])
    _rules_in_action(service, dune_id, foundation_id, member_ids)
    _concurrency()


if __name__ == "__main__":
    main()
