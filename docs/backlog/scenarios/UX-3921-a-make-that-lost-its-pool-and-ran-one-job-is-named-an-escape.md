# UX-3921: a make that lost its pool and ran one job is named a pool escape

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 330's breaker on 71186d455 (`UX-1844`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_a_make_with_its_own_width_is_named_a_pool_escape.py

## Motivation

A gated make whose pool is gone fails closed: its seed is swallowed, it runs one job, and says so. The report still names it, `own pool`, width 8, 8 job slots, though it ran one:

```text
$BGA_TOKEN relay 3 -- sh -c 'unshare -r env -u MAKEFLAGS make -j8'    4.3, 4.4.1   peak 1   named, 8 slots
BGA_POOL=1:1:/nope env -u MAKEFLAGS make -j8                          4.3, 4.4.1   peak 1   named, 8 slots
ulimit -n 12; make -j3                                                4.3, 4.4.1   peak 1   named, before UX-1844 too
```

The advisor of round 330 called this the change's largest risk: a rare make that runs slow, and a report that says the opposite. Raised to High for it.

No `attached` row binds that make, as no relay fed it, so its argv width names it.

## Decomposition

surfaces: `swallow`/`ungated` in `jsgate.c`; `pool_escapes.py`
inputs: the three above; a make that really mints and runs 8
gap: nothing in the ledger says a make failed closed
track: a row from the gate: the jobs seen at once are a hook's guess where it lost a line

## Required Fix

A make that failed closed is not named as one that ran past the pool.

## Out of Scope

Feeding such a make.

## Acceptance Test

The three inputs name nothing; `make -j8` with no gate is still named. Mutation: the fix undone (red).

## Outcome (round 330, 2026-12-26)

Found again by round 330's advisor and by Codex on PR 564 (P1), so it closes with `UX-1844`. A gate that finds no pool to feed its make from, or cannot start
the relay, writes an `alone` row: the make, its own pool, width 1. `relay_bindings` reads it as it reads an `attached` one, so a make bound at one job is named only if it ran more.

```text
                                                       4.3, 4.4.1   before     now
BGA_POOL=1:1:/nope env -u MAKEFLAGS make -j8           peak 1       8 slots    -
the same, its recipe a $(MAKE)                         peak 1       8 slots    -
ulimit -n 12; make -j3                                 peak 1       3 slots    -
```

A make whose relay exited has its row too, by the copy's ledger (`BGA_ATTACHED`); the reader, which knows no parent of it, named it neither before nor now.

| mutation | reddened |
|---|---|
| the gate writes no row | the four cells, both makes |
| `BGA_ATTACHED` unread | the exited relay's |
| `alone` unread by the classifier | the three above |

**The breaker on it** (33700e5f5): no High; no ledger path blocked, killed or changed a make. Filed: [`UX-3924`](UX-3924-a-shell-function-in-a-recipe-reads-as-one-job-past-the-relay.md), [`UX-3925`](UX-3925-a-pool-below-a-make-that-lost-its-own-is-read-as-that-makes.md).

**Deviation:** none. The report does not say how many makes ran alone: [`UX-3923`](UX-3923-the-report-does-not-say-which-makes-lost-the-pool.md).
