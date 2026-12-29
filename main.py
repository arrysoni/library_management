from collections.abc import Callable
from datetime import date
from queue import Queue
from threading import Barrier, BrokenBarrierError, Thread

from library.exceptions import (
    AlreadyBorrowedError,
    LibraryError,
    LoanLimitExceededError,
    LoanNotFoundError,
    MemberNotFoundError,
    NoCopiesAvailableError,
    ValidationError,
)
from library.service import LibraryService


def format_cents(cents: int) -> str:
    dollars, remaining_cents = divmod(cents, 100)
    return f"${dollars}.{remaining_cents:02d}"


def _format_date(value: date) -> str:
    return f"{value.strftime('%b')} {value.day}, {value.year}"


def _setup(
    service: LibraryService,
) -> tuple[dict[int, str], dict[int, str]]:
    print("LIBRARY DEMO")
    print("============")
    print()
    print("1. Setting up the library")

    books = {
        service.add_book("Dune", "Frank Herbert", 1): "Dune",
        service.add_book("Foundation", "Isaac Asimov", 2): "Foundation",
    }
    members = {
        service.add_member(name): name for name in ("Paul", "Jessica", "Leto")
    }

    print("   Books on the shelf:")
    print('     - "Dune" by Frank Herbert ............ 1 copy')
    print('     - "Foundation" by Isaac Asimov ....... 2 copies')
    print(f"   Members: {', '.join(members.values())}")
    return books, members


def _show_rejection(
    action: Callable[..., object],
    message: str,
    expected_error: type[LibraryError],
    *args: object,
) -> None:
    try:
        action(*args)
    except LibraryError as error:
        if type(error) is not expected_error:
            raise RuntimeError(
                f"expected {expected_error.__name__}, got {type(error).__name__}"
            ) from error
        print(f"     Refused: {message:<52} [{type(error).__name__}]")
    else:
        raise RuntimeError("expected a library rule to reject the operation")


def _print_fee(fee_cents: int, days_late: int) -> None:
    if days_late:
        print(f"     Late fee: {format_cents(fee_cents)}  ({days_late} days x 25 cents)")
    else:
        print(f"     Late fee: {format_cents(fee_cents)} (on time)")


def _borrow_and_return(
    service: LibraryService,
    books: dict[int, str],
    members: dict[int, str],
) -> None:
    print()
    print("2. Borrowing and returning")
    dune_id = next(book_id for book_id, title in books.items() if title == "Dune")
    paul_id = next(member_id for member_id, name in members.items() if name == "Paul")
    paul = members[paul_id]
    dune = books[dune_id]

    borrowed_on = date(2024, 1, 1)
    returned_on = date(2024, 1, 15)
    copies_before = service.available_copies(dune_id)
    service.borrow(paul_id, dune_id, borrowed_on)
    copies_after = service.available_copies(dune_id)
    print(f'   {paul} borrows "{dune}" on {_format_date(borrowed_on)}.')
    print(f'     Copies of "{dune}" left on the shelf: {copies_before} -> {copies_after}')
    for loan in service.loans_for(paul_id):
        print(
            f'     {paul}\'s books: "{books[loan.book_id]}" '
            f"(due back {_format_date(loan.due_date)})"
        )
    fee = service.return_book(paul_id, dune_id, returned_on)
    print(f'   {paul} returns "{dune}" on {_format_date(returned_on)} (on time).')
    _print_fee(fee, 0)

    borrowed_on = date(2024, 1, 16)
    returned_on = date(2024, 2, 5)
    service.borrow(paul_id, dune_id, borrowed_on)
    fee = service.return_book(paul_id, dune_id, returned_on)
    days_late = max(0, (returned_on - borrowed_on).days - 14)
    print(f'   {paul} borrows "{dune}" again on Jan 16 and returns it on Feb 5 (6 days late).')
    _print_fee(fee, days_late)


def _rules_in_action(
    service: LibraryService,
    books: dict[int, str],
    members: dict[int, str],
) -> None:
    print()
    print("3. The rules at work (each of these should be refused)")
    paul_id = next(member_id for member_id, name in members.items() if name == "Paul")
    jessica_id = next(
        member_id for member_id, name in members.items() if name == "Jessica"
    )
    leto_id = next(member_id for member_id, name in members.items() if name == "Leto")
    dune_id = next(book_id for book_id, title in books.items() if title == "Dune")
    foundation_id = next(
        book_id for book_id, title in books.items() if title == "Foundation"
    )
    paul, jessica = members[paul_id], members[jessica_id]
    dune, foundation = books[dune_id], books[foundation_id]
    borrowed_on = date(2024, 2, 21)
    returned_on = date(2024, 3, 6)

    print(f'   ✗ {jessica} tries to borrow "{dune}" while {paul} has the only copy.')
    service.borrow(paul_id, dune_id, borrowed_on)
    _show_rejection(
        service.borrow,
        f'no copies of "{dune}" are left.',
        NoCopiesAvailableError,
        jessica_id,
        dune_id,
        borrowed_on,
    )
    service.return_book(paul_id, dune_id, returned_on)

    print(f'   ✗ {paul} tries to borrow a second copy of "{foundation}".')
    service.borrow(paul_id, foundation_id, borrowed_on)
    _show_rejection(
        service.borrow,
        f'{paul} already has "{foundation}".',
        AlreadyBorrowedError,
        paul_id,
        foundation_id,
        borrowed_on,
    )
    service.return_book(paul_id, foundation_id, returned_on)

    hyperion_id = service.add_book("Hyperion", "Dan Simmons", 1)
    neuromancer_id = service.add_book("Neuromancer", "William Gibson", 1)
    books[hyperion_id] = "Hyperion"
    books[neuromancer_id] = "Neuromancer"
    for book_id in (dune_id, foundation_id, hyperion_id):
        service.borrow(leto_id, book_id, borrowed_on)
    print(f"   ✗ {members[leto_id]} has 3 books and tries to borrow a 4th.")
    _show_rejection(
        service.borrow,
        "the limit is 3 books at a time.",
        LoanLimitExceededError,
        leto_id,
        neuromancer_id,
        borrowed_on,
    )

    print(f'   ✗ {jessica} tries to return "{foundation}", which she never borrowed.')
    _show_rejection(
        service.return_book,
        f'{jessica} doesn\'t have "{foundation}".',
        LoanNotFoundError,
        jessica_id,
        foundation_id,
        returned_on,
    )

    print("   ✗ Someone looks up member #999, who doesn't exist.")
    _show_rejection(
        service.loans_for,
        "there is no member #999.",
        MemberNotFoundError,
        999,
    )

    print("   ✗ Someone adds a book with a blank title.")
    _show_rejection(
        service.add_book,
        "a book needs a title.",
        ValidationError,
        "   ",
        "Author",
        1,
    )


def _concurrency() -> None:
    print()
    print("4. Many people at once")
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
    print("   20 people try to borrow the only copy of a book at the exact same moment.")
    print("   ✓ 1 person got it. 19 were told no copies were left.")
    print("   (Without the locks, more than one person could get the same copy.)")


def main() -> None:
    service = LibraryService()
    books, members = _setup(service)
    _borrow_and_return(service, books, members)
    _rules_in_action(service, books, members)
    _concurrency()
    print()
    print("All rules behaved as expected.")


if __name__ == "__main__":
    main()
