# UX-3920: a make that borrows idle tokens is named a pool escape

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-2044`'s reproduction, round 330 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_a_make_with_its_own_width_is_named_a_pool_escape.py

## Motivation

Under `adaptive`, the default, a relay lends a `make -jN` idle tokens past N. `UX-1859`'s rule reads any make over its relay's width as an escape, so the report says
of a make whose every job was paid for that it started a pool of its own. A pool of 4, eight recipes, the gate loaded, hook and ledger read by `read_jobserver_escapes` (`e9fc7c600`):

```text
command                          4.2.1             4.3        4.4.1
make -j2                         named             named      named
Makefile MAKEFLAGS += -j2        no pool minted    named      named
Makefile MAKEFLAGS += -j8        no pool minted    not named  not named
```

## Decomposition

surfaces: `relay_bindings` in `tools/native_trace/pool_escapes.py`
inputs: `-jN` below and above the pool; `ceiling`, `adaptive`; a ledger cut mid-run
gap: the width is a floor under `adaptive`, not a bound
track: bounded; [`UX-1844`](UX-1844-an-emptied-makeflags-override-hides-the-pools-auth-from-sub-makes.md)'s Decision carries it

## Required Fix

A make on a relay's pool is named only when it ran more jobs at once than its relay held tokens for.

## Out of Scope

Whether `adaptive` is the right default.

## Acceptance Test

The table's cells name nothing, and a make over the tokens its relay held is still named. Mutation: the bound read as the width (red).

## Outcome (round 330, 2026-12-26)

Built with [`UX-1844`](UX-1844-an-emptied-makeflags-override-hides-the-pools-auth-from-sub-makes.md): a relay writes `held`, the most tokens it held at once, in its own rows, and the classifier's bound is that and make's own slot where it is more than the width.
A gated `make -j2` on 4.3 and 4.4.1, a wrapped ungated one, and one below another relay each ran 4 jobs of a pool of 4: named before, nothing now; the same capture with `held` taken out of its rows
names them.

| mutation | reddened |
|---|---|
| the bound read as the width | 5 |
| the first row's bound kept, not the largest | 3 |
| `held` left out of the row | 3 |
| the row with no make unread; not written below a relay | 2; 1 |
| the ledger's path not handed below a relay | 2 |

**Deviation:** none.
