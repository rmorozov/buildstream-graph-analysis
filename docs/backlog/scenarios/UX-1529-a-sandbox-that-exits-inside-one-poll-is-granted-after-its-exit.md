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
[after the listing]    Stall: broker never reached open _read_rows       # the read had no name of its own
decisions_read_failed  Stall: broker never reached open _read_rows
3 failed, 20 passed     # the 20 committed walk seeds miss it
$ many.py 0 500         # walk(seed), exit_undecided dropped, 72a6d6d18's pool.py
16 red of 500: 15 "surplus 3 > the 0 clients minted" (36 51 61 75 120 146 148 ...), 1 seed 94 (below)
```

### The close, measured

```text
$ python3 -m pytest -n 1 -q tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py
57 passed
$ many.py 0 500         # the same walk, this pool.py
1 red of 500: seed 94 "a controller final row names 0 of a 6 shortfall" - red on 72a6d6d18 with exit_undecided kept
```

The decision as written failed walk seed 3: the listing saw `m.bst.done`, the decisions read that followed failed
(`_complete_rows` reads EIO as "nothing new"), the exit applied, and the next poll read the decision and granted 3 that
were never drained. `_read_rows` now returns None for an unreadable file and `poll` applies its listed exits only after
a good read; `_complete_rows` keeps its contract on top of it. `_SITES` renames `_scan_done`/`_complete_rows` to
`_list_done`/`_read_rows`; the site-coverage walk widens from 20 to 50 seeds, because with early exits allowed the first
seed to interleave `_put_tokens`' `select.poll` is 47 (it was 1 on 72a6d6d18, the only one of 0-29).

### Mutations verified red and reverted (2)

Against `test_the_pool_never_holds_more_than_its_ceiling.py` (57 tests), `-n 1`, `pool.py` restored from a copy.

| # | mutation | red |
|---|---|---|
| M1 | today's order: `_scan_decisions` then `_scan_done(self._list_done())` | 2: both `inside_one_poll` cases |
| M2 | the listed exits applied whether or not the decisions read succeeded | 4: `decisions_read_failed`, walk seed 3, site coverage, replay |
