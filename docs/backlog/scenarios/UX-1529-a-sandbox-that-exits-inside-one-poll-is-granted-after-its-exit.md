# UX-1529: a sandbox that starts and exits inside one broker poll is granted the vault after its exit

**Priority:** High | **Status:** 🟢 Done | **Depends on:** `UX-1510` | **Found by:** the round-182 UX-1510 review-fix harness | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py`

## Motivation

A sandbox that starts and exits between `_scan_decisions` and `_scan_done` is granted the vault after its exit. Three
tokens are stranded, then booked as surplus at stop.

## Decomposition

surfaces: the broker poll order (`_scan_decisions`, `_scan_done`) in the jobserver package
guards: a sandbox that exits in the same poll it started is never granted tokens after its exit
gap: no test interleaves a start and an exit inside one poll
track: judgement; the architect names the invariant

## Required Fix

Process a sandbox's done marker before any grant decided in the same poll, or refuse a grant to a sandbox already
marked done.

## Out of Scope

Surplus accounting at stop (only the grant order is in scope).

## Acceptance Test

A start-and-exit inside one poll grants nothing after the exit; no token is booked as surplus. Mutation: reorder the
scans back (red).

## Decision

Architect, 2026-12-02.

```text
Route:     Broker.poll lists the .done markers, then reads the decisions file, then applies those exits, then grants.
           The shim writes its decision before bwrap runs and its marker after waitpid, so every listed marker has
           its decision read in the same poll: running, then done, nothing granted
Rejected:  refusing grants to an element already marked done (locks out the second sandbox)
Residual:  a sandbox that exits after the listing can be granted once; the next poll drains it
Files:     tools/jobserver/pool.py (poll, _scan_done); tests/jobserver_harness.py (drop the exit_undecided skip);
           tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py (the pin flips; the walk allows early exits)
Mutation:  today's order, decisions read before the listing
Invariant: every token granted to a proxy is drained, by a later exit or at stop
```

## Outcome

### The gap, measured

```text
$ python3 -m pytest -n 1 -q tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py \
    -k "inside_one_poll or decisions_read_failed or seeded_walk"      # the new tests and harness on 72a6d6d18's pool.py
[before the listing]   E   assert (3 == 0)              # granted 3 after its exit, never drained
3 failed, 20 passed     # the 20 committed walk seeds miss it
$ sweep_tree.py 72a6d6d18-with-early-exits 0 500
16 red of 500: 15 "surplus 3 > the 0 clients minted" (36 51 61 75 120 146 148 ...), 1 seed 94 (below)
```

### The close, measured

```text
$ python3 -m pytest -n 1 -q tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py \
    tests/unit/test_an_exit_refund_the_vault_refused_is_a_debt_retried.py
88 passed
$ python3 -m tests.jobserver_harness 0 3000        # the sweep, committed with the review fix
2 red of 3000 (classes in UX-1530's Outcome; none is this row's)
```

`poll` lists the markers, probes shim liveness (UX-1530), reads the decisions, then applies the listed exits. A
listed exit waits for a good read: `_read_rows` returns None for an unreadable file and `([], offset)` for an absent
one (no file yet is no row yet). After `_UNREAD_POLLS` (10) unreadable polls in a row the listed exits apply and one
`decisions_unread` row names it; a row read later runs for one poll, until the liveness test ends it.

Residual: a sandbox that exits after the listing is granted once, then drained by the next poll; with the liveness
test able to tell, the same poll drops it before the grant. `test_a_sandbox_that_starts_and_exits_inside_one_poll`
asserts both cases with liveness unsure (`kill` refused), the only state in which order and gate decide.

### Mutations verified red and reverted (4)

Against the two files above (85 tests at 9f7b5633a), `-n 1`, `pool.py` restored from a copy.

| # | mutation | red |
|---|---|---|
| M1 | today's order: the decisions read before the listing | 3: both `inside_one_poll` cases, `decisions_read_failed` |
| M2 | the listed exits applied whether or not the decisions read succeeded | 2: `decisions_read_failed`, `unreadable_for_ten_polls` |
| M3 | an unreadable file never applies its listed exits | 1: `unreadable_for_ten_polls` |
| M4 | an absent decisions file read as unreadable | 1: `test_an_absent_decisions_file_holds_no_exit` |

### Review fixes (the verifier's hold on fd65de889)

- F2: M2 survived at 6e27c8abf (60 passed) because a decision row re-armed the marker. With the re-arm gone M2 reddens
  only with liveness unsure, so `decisions_read_failed` now runs that way and asserts no grant after each poll.
- An absent or permanently unreadable decisions file deferred every listed exit forever: absent now reads as no rows,
  EIO is retried 10 polls (M3, M4).
- The closed row's note now states the after-listing residual.
- The site-coverage walk widens from 20 to 50 seeds: with early exits allowed, the first seed to interleave
  `_put_tokens`' `select.poll` is 47 (it was 1 on 72a6d6d18, the only one of 0-29).
