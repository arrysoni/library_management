# Library Management System

[![CI](https://github.com/arrysoni/library_management/actions/workflows/ci.yml/badge.svg)](https://github.com/arrysoni/library_management/actions/workflows/ci.yml)

A small, thread-safe library system in Python. Members borrow and return books, the service enforces the lending rules, and late fees are calculated in integer cents. Storage is in-memory behind a repository interface, so a database can replace it later without touching the business logic.

**Guiding principle: correctness first, then scalability.** Every design choice below is correct first. Among the correct options, I picked the one that lets the most work run in parallel.

---

## 1. Quick start (macOS)

These commands are written for macOS (Terminal, zsh). On a Mac, use `python3`; plain `python` may not exist outside a virtual environment.

```bash
# Set up (one time)
python3 -m venv .venv
source .venv/bin/activate              # your prompt should now start with (.venv)
pip install -r requirements-dev.txt    # pytest, ruff, mypy (includes everything in requirements.txt)

# Run
python3 main.py                        # run the demo

# Check
ruff check . && mypy                   # lint + strict type check
python3 -m pytest -v                   # run all tests
python3 -m pytest tests/test_concurrency.py -v   # run only the concurrency tests
```

To run the demo and tests without the dev tools, `pip install -r requirements.txt` (only pytest) is enough.

In a new terminal window, run `source .venv/bin/activate` again before the other commands.

Tested in CI on Python 3.10–3.14.

### Demo output

```text
LIBRARY DEMO
============

1. Setting up the library
   Books on the shelf:
     - "Dune" by Frank Herbert ............ 1 copy
     - "Foundation" by Isaac Asimov ....... 2 copies
   Members: Paul, Jessica, Leto

2. Borrowing and returning
   Paul borrows "Dune" on Jan 1, 2024.
     Copies of "Dune" left on the shelf: 1 -> 0
     Paul's books: "Dune" (due back Jan 15, 2024)
   Paul returns "Dune" on Jan 15, 2024 (on time).
     Late fee: $0.00 (on time)
   Paul borrows "Dune" again on Jan 16 and returns it on Feb 5 (6 days late).
     Late fee: $1.50  (6 days x 25 cents)

3. The rules at work (each of these should be refused)
   ✗ Jessica tries to borrow "Dune" while Paul has the only copy.
     Refused: no copies of "Dune" are left.                        [NoCopiesAvailableError]
   ✗ Paul tries to borrow a second copy of "Foundation".
     Refused: Paul already has "Foundation".                       [AlreadyBorrowedError]
   ✗ Leto has 3 books and tries to borrow a 4th.
     Refused: the limit is 3 books at a time.                      [LoanLimitExceededError]
   ✗ Jessica tries to return "Foundation", which she never borrowed.
     Refused: Jessica doesn't have "Foundation".                   [LoanNotFoundError]
   ✗ Someone looks up member #999, who doesn't exist.
     Refused: there is no member #999.                             [MemberNotFoundError]
   ✗ Someone adds a book with a blank title.
     Refused: a book needs a title.                                [ValidationError]

4. Many people at once
   20 people try to borrow the only copy of a book at the exact same moment.
   ✓ 1 person got it. 19 were told no copies were left.
   (Without the locks, more than one person could get the same copy.)

All rules behaved as expected.
```

---

## 2. What the system does

### Data
| Entity | Field | Rules |
|---|---|---|
| Book | `title` | required, trimmed, ≤ 200 characters |
| Book | `author` | required, trimmed |
| Book | `total_copies` | integer, ≥ 1 |
| Member | `name` | required, trimmed, ≤ 100 characters |

### Operations
| Operation | Returns |
|---|---|
| `add_book(title, author, total_copies)` | new book id |
| `add_member(name)` | new member id |
| `borrow(member_id, book_id, borrowed_on)` | new loan id |
| `return_book(member_id, book_id, returned_on)` | late fee in cents |
| `available_copies(book_id)` | number of copies on the shelf |
| `loans_for(member_id)` | the member's active loans |

### Rules
1. A book can't be borrowed if no copies are left.
2. A member can have at most 3 active loans.
3. A member can't borrow the same book again while the first loan is active.
4. A member can only return a book they actually borrowed.
5. The loan period is 14 days, and the late fee is 25 cents per day late. Returning on day 14 costs 0; returning on day 15 costs 25.
6. An unknown member id or book id raises an error.
7. The service can be called from many threads at once. If several members try to borrow the last copy at the same time, exactly one succeeds.

---

## 3. Project layout

```
library/
  __init__.py      # package marker
  models.py        # Book, Member, Loan, plus input validation
  exceptions.py    # all custom exceptions
  repository.py    # storage interface + InMemoryRepository
  service.py       # business rules + locking
main.py            # demo script
requirements.txt   # pytest test dependency
tests/
  __init__.py
  test_exceptions.py   # exception hierarchy and messages
  test_models.py       # validation and boundaries
  test_repository.py   # repository behavior and concurrency
  test_service.py      # business rules
  test_late_fees.py    # fee boundaries
  test_concurrency.py  # race-condition tests
  test_main.py         # demo smoke test
```

**Dependency direction:** `main → service → repository → models`. `exceptions` can be used by every layer.

**Why layers?** Each file has one job, so each can be understood, tested, and replaced separately:
- **models** know what valid data looks like, and nothing about storage or rules.
- **repository** knows how to store and find data, and nothing about rules.
- **service** knows the rules and handles thread safety, and nothing about how data is stored.
- **main** only shows the system working.

Swapping in-memory storage for SQLite means writing one new repository class. The service and its tests don't change.

---

## 4. Design decisions

Every decision follows the same format: **Decision → Why → Tradeoff**.

### 4.1 Storage: in-memory, behind a repository interface
- **Decision:** a `Repository` interface (abstract base class) with one implementation, `InMemoryRepository`, built on Python dicts.
- **Why:** it needs no setup, tests run fast, and the code stays easy to follow. The interface means the service never depends on how data is stored. Repository tests run through a fixture, so a SQLite implementation can reuse them. The frozen model objects are safe to share across threads, and callers can't mutate stored state through returned objects.
- **Tradeoff:** data is lost when the program exits. The next step is a `SqliteRepository` (see [Section 9](#9-scaling-path)).

### 4.2 Concurrency: per-member and per-book locks, always taken in the same order
- **Decision:** every member and every book gets its own lock. Any operation that touches a member and a book takes the **member lock first, then the book lock**, and holds both for the whole check-then-act sequence.
- **Why it's correct:** each rule depends on only one member and one book:

  | Rule | Depends on | Protected by |
  |---|---|---|
  | Max 3 active loans | the member's active loans | member lock |
  | No duplicate active loan | the member's active loans | member lock |
  | Return only what you borrowed | the member's active loans | member lock |
  | Copies available | the book's active loans | book lock |

  The checks and the write that depends on them happen while both locks are held, so no other thread can change that state in between. Two threads racing for the last copy need the same book lock, so one has to wait. By the time it gets the lock, the copy is gone and it fails correctly.
- **Why it can't deadlock:** an operation never holds more than one member lock and one book lock, and always takes them in the same order (member, then book). Deadlock needs two threads each holding a lock the other wants, and a single fixed order makes that impossible.
- **Why it scales better than one global lock:** with a single lock, every request waits in one line, even two members borrowing two different books. With per-entity locks, only requests touching the *same* member or the *same* book wait for each other.
- **How the locks stay correct:**
  - `add_book` / `add_member` create the entity and its per-entity lock under the registry lock before returning the id.
  - Looking up an id's lock also uses the registry lock; a missing lock means the id is unknown.
  - Never take the registry lock while holding a member or book lock.
  - Lock order is member lock, then book lock, then the repository's internal lock.
  - Every check and its dependent write happen inside the same `with`; repository methods are atomic under the innermost repository lock.
  - Read operations that return collections create new lists, never expose live internal lists.
  - `_pause_before_write` is a no-op test hook called inside the borrow locks, just before adding a loan. The last-copy, loan-limit, and duplicate-borrow tests replace it with `time.sleep(0)` to force a thread switch at that point, exposing regressions in the locks that protect those checks.
- **Tradeoff:** more code and more rules to follow than a single global lock. That's why the rules are written down here and covered by tests (see [Section 6](#6-concurrency-tests)).
- **Honest limit:** CPython's GIL means threads don't run Python code truly in parallel. The gain is that unrelated requests don't block each other, which matters most once storage involves I/O. Locks also only work inside **one process**. With several processes or servers, correctness has to come from the database (see [Section 9](#9-scaling-path)).

### 4.3 Availability is calculated from active loans, not stored as a counter
- **Decision:** `available_copies = total_copies − number of active loans for that book`. Active loans are indexed by book and by member, so this is a quick lookup, not a scan.
- **Why:** there's one source of truth. A separate counter could drift out of sync with the loans if one update succeeded and the other didn't.
- **Tradeoff:** two indexes to keep up to date. Both are updated in one place, under the repository lock.

### 4.4 Returned loans are kept as history
- **Decision:** a loan has a `returned_on` date. While it's `None`, the loan is active. On return, the loan leaves the active indexes and moves to history.
- **Why:** no data is thrown away, so features like "borrowing history" or reports can be added later.
- **Tradeoff:** memory grows over time. Fine for this scope, and a database would handle it.

### 4.5 IDs: incrementing integers
- **Decision:** ids start at 1 and count up, generated under a lock.
- **Why:** easy to read in tests, logs, and the demo. The lock guarantees two threads never get the same id.
- **Tradeoff:** ids are guessable, and they don't work across several servers. UUIDs or database-generated ids would solve both later.

### 4.6 Validation lives in model factory methods
- **Decision:** `Book.create(...)` and `Member.create(...)` trim and validate input; `Loan.create(...)` validates loan input. The factories build frozen model objects.
- **Why:** the factories centralize input validation for normal service use. Frozen models are safe to share across threads, and callers can't mutate stored state through returned objects. `Loan.mark_returned` validates the return date; an already-returned loan raises `LoanNotFoundError`.
- **Tradeoff:** dataclass constructors remain callable, so callers should use the factories to get validated models.

### 4.7 Dates and late fees
- **Decision:** dates are `datetime.date` values passed in by the caller. `Loan.late_fee_cents` calculates the fee in integer cents.

  ```
  days_kept = (returned_on − borrowed_on).days
  days_late = max(0, days_kept − 14)
  fee_cents = days_late × 25
  ```
- **Why:**
  - `date` instead of `datetime`: the rules are in whole days, so time zones and times of day would only add bugs.
  - **Caller passes the date** instead of the code reading the system clock: tests can use any date and always get the same result.
  - **Integer cents** instead of floats: floats can't represent money exactly (`0.1 + 0.2 != 0.3`), and integers always add up correctly.
  - The values `14` and `25` are named constants (`LOAN_PERIOD_DAYS`, `LATE_FEE_CENTS_PER_DAY`), so they're easy to find and change.
- **Tradeoff:** callers must always pass a date. A real system would inject a clock.

  | Returned after | Fee (cents) |
  |---|---|
  | 0 days (same day) | 0 |
  | 14 days | 0 |
  | 15 days | 25 |
  | 20 days | 150 |
  | before the borrow date | `InvalidDateError` |

### 4.8 Custom exception hierarchy
```
LibraryError
├── ValidationError          bad input (empty title, too long, bad copy count)
├── NotFoundError
│   ├── BookNotFoundError
│   └── MemberNotFoundError
├── RuleViolationError
│   ├── NoCopiesAvailableError
│   ├── LoanLimitExceededError
│   ├── AlreadyBorrowedError
│   └── LoanNotFoundError    returning a book that wasn't borrowed
└── InvalidDateError         return date before the borrow date
```
- **Why:** each failure has its own type, so tests check exactly what went wrong (`pytest.raises(LoanLimitExceededError)`) instead of matching message text. Callers can catch a whole group (`except NotFoundError`) or everything (`except LibraryError`).
- **Tradeoff:** more classes, but each is one line.

### 4.9 Fixed order of checks
`borrow` checks, in this order:
0. Input types: ids are exact `int` values and dates are real `date` values → `ValidationError`
1. Member exists → `MemberNotFoundError`
2. Book exists → `BookNotFoundError`
3. Member doesn't already have this book → `AlreadyBorrowedError`
4. Member has fewer than 3 active loans → `LoanLimitExceededError`
5. A copy is available → `NoCopiesAvailableError`

`return_book` checks:
0. Input types: ids are exact `int` values and dates are real `date` values → `ValidationError`
1. Member exists → `MemberNotFoundError`
2. Book exists → `BookNotFoundError`
3. Member has an active loan for this book → `LoanNotFoundError`
4. `returned_on` isn't before `borrowed_on` → `InvalidDateError`

- **Why:** when more than one thing is wrong, the error is always the same, so behavior is predictable and testable. Existence checks come first because nothing else makes sense for an id that doesn't exist. Checks about the member come before checks about the book's stock because they describe the member's own mistake.
- `True == 1` in Python, so without the exact-int check, `True` would match id `1`.
- **Tradeoff:** none really. It's a choice that just has to be written down and tested.

---

## 5. Rules → where they're enforced → tests

| Rule | Enforced in | Test |
|---|---|---|
| Title required, trimmed, ≤ 200 | `Book.create` | `test_title_blank_rejected`, `test_title_trimmed`, `test_title_200_ok_201_rejected` |
| Author required, trimmed | `Book.create` | `test_author_blank_rejected` |
| Copies integer ≥ 1 | `Book.create` | `test_copies_zero_rejected`, `test_copies_bool_rejected`, `test_copies_float_rejected` |
| Name required, trimmed, ≤ 100 | `Member.create` | `test_name_blank_rejected`, `test_name_100_ok_101_rejected` |
| Ids must be real ints | `LibraryService` (all operations) | `test_bool_id_rejected` |
| Exception hierarchy and messages | `library.exceptions` | `test_exception_hierarchy`, `test_exception_attributes_and_messages` |
| No copies → error | `LibraryService.borrow` | `test_borrow_fails_when_no_copies` |
| Max 3 active loans | `LibraryService.borrow` | `test_fourth_loan_rejected`, `test_can_borrow_again_after_return` |
| No duplicate active loan | `LibraryService.borrow` | `test_same_book_twice_rejected`, `test_same_book_after_return_ok` |
| Return only what you borrowed | `LibraryService.return_book` | `test_return_without_loan_rejected`, `test_double_return_rejected`, `test_return_other_members_loan_rejected` |
| Return concurrent duplicate calls | per-member/per-book locks | `test_concurrent_double_return_exactly_one_succeeds` |
| Return then borrow last copy | per-member/per-book locks | `test_return_then_borrow_last_copy` |
| Return check order | `LibraryService.return_book` | `test_return_check_order` |
| Return only once | `Loan.mark_returned` | `test_mark_returned_twice_rejected` |
| Late fee | `Loan.late_fee_cents` | `test_late_fee_boundaries` (parametrized) |
| Unknown ids | `LibraryService` (all operations) | `test_unknown_member_rejected`, `test_unknown_book_rejected` |
| Check order | `LibraryService.borrow` | `test_borrow_check_order` |
| Last copy → exactly one winner | `LibraryService.borrow` + per-member/per-book locks | `test_last_copy_exactly_one_winner` |
| Max 3 active loans under concurrency | per-member lock | `test_loan_limit_under_concurrency` |
| No duplicate under concurrency | repository guard + per-member lock | `test_duplicate_borrow_under_concurrency` |
| No deadlock; invariants hold | fixed lock order | `test_mixed_operations_no_deadlock_and_invariants` |
| Demo runs end to end | `main.py` | `test_demo_runs` |

---

## 6. Concurrency tests

All concurrency tests use a `threading.Barrier`, so every thread starts at the same moment. Without it, threads might run one after another and a broken implementation could pass by luck. Each test runs several times in a loop to catch races that only show up occasionally.

Checking that the tests can fail: `Add concurrency tests that expose the borrow race (xfail)` added these tests before any service locks. A pause hook forces a thread switch between the checks and the write. Without locks:

- last copy: 2 members got the only copy (iteration 2)
- loan limit: 9 loans went through for a member capped at 3 (iteration 0)
- mixed operations: a book reached -1 available copies, with no forced pause at all (iteration 15)
- duplicate borrow: passed (the repository's duplicate guard; see Section 9)

`Add per-member and per-book locking` added per-member and per-book locks and removed the xfail markers. All four tests pass in the repeated runs. The pause hook remains in the borrow path; the last-copy, loan-limit, and duplicate-borrow tests replace it with a forced yield.

| Test | Setup | Expected |
|---|---|---|
| `test_last_copy_exactly_one_winner` | 1 book with 1 copy, 50 members, 50 threads | exactly 1 success, 49 `NoCopiesAvailableError`, `available_copies == 0` |
| `test_loan_limit_under_concurrency` | 1 member, 10 books, 10 threads | exactly 3 successes, 7 `LoanLimitExceededError` |
| `test_duplicate_borrow_under_concurrency` | 1 member, 1 book with many copies, 10 threads | exactly 1 success, 9 `AlreadyBorrowedError` |
| `test_mixed_operations_no_deadlock_and_invariants` | 10 members, 5 books, 20 threads, random operations | threads finish; copies and member loan counts remain in bounds |
| `test_concurrent_double_return_exactly_one_succeeds` | 1 member returns the same loan in 10 threads | 1 return succeeds, 9 `LoanNotFoundError` |
| `test_return_then_borrow_last_copy` | 1 return and 10 borrow attempts start together | return succeeds; at most 1 borrow succeeds and at most 1 active loan remains |

---

## 7. Assumptions

- Day counting: the due date is `borrowed_on + 14 days`. Returning on that date is on time.
- A return dated before the borrow date is an error (`InvalidDateError`), not a fee of 0.
- `loans_for` returns **active** loans only. History is kept but not exposed yet.
- Length limits apply **after** trimming. `"   "` trims to empty and is rejected.
- Lengths are measured in Unicode code points (Python `len`).
- `total_copies` must be a real `int`. `True` is rejected (in Python `bool` is a subclass of `int`), and so is `3.0`.
- No length limit was given for `author`, so it's required and trimmed with no maximum.
- Duplicate titles and duplicate member names are allowed. They're different books or people with different ids.
- `total_copies` can't be changed after a book is added (no operation for it was requested).

---

## 8. Tradeoffs at a glance

| Choice | What it gives | What it costs |
|---|---|---|
| In-memory storage | speed, simplicity, fast tests | data lost on exit |
| Per-entity locks | correct, and unrelated requests run in parallel | more rules to follow than one global lock |
| Availability calculated from loans | one source of truth | two indexes to maintain |
| Caller-supplied dates | predictable tests | callers must pass dates |
| Integer ids | readable | guessable; single-process only |
| Exception hierarchy | precise tests and error handling | more classes |
| Pause hook in the service | race tests that fail every time if a lock is removed | one no-op line of test-only code |

---

## 9. Scaling path

In-process locks only protect one running program. To scale across processes or servers, move the guarantees into the database:

1. **`SqliteRepository`** (then Postgres), behind the same interface. The service doesn't change.
2. **Last copy:** `UPDATE books SET available = available - 1 WHERE id = ? AND available > 0`, then check `rowcount`. The database makes the check and the write one atomic step.
3. **No duplicate active loan:** a partial unique index on `(member_id, book_id) WHERE returned_on IS NULL`. The database rejects duplicates even if application code has a bug. The in-memory duplicate guard mirrors this constraint.
4. **3-loan limit:** check inside a transaction with a row lock on the member (`SELECT ... FOR UPDATE` in Postgres, `BEGIN IMMEDIATE` in SQLite).
5. **IDs:** database-generated keys or UUIDs.

---

## 10. Next steps

- [ ] `SqliteRepository` (same interface, no service changes)
- [ ] **Waitlist (stretch):** returns put an event on a `queue.Queue`, and a background worker notifies the first waiting member. The worker stops cleanly when it receives a sentinel value. It notifies only, without borrowing automatically, so the worker never competes with other borrowers for the copy.
- [ ] Injected clock instead of caller-supplied dates
- [ ] `argparse` CLI (makes sense once storage persists)
- [ ] Expose loan history through a public repository method and `loans_for(member_id, include_returned=True)`, so repository tests stop reading private attributes.
