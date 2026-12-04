# UX-1642: a ledger truncated or rotated under the audit drops a dead holder from the final row

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** `UX-1640` | **Found by:** the round-191 `UX-1640` harness (a truncate or rotate at the audit's refresh open) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** test_each_breaker_find_replays_under_the_harness.py

## Motivation

A host wrapper takes 2 tokens and acquires; the audit's tail reads the acquire; the wrapper is killed. The next
`_HolderTail.refresh` open meets a truncate or rotate and starts over with `outstanding = {}`, so the final row reads
`balanced: False` with debt 0 and outstanding 0:

```text
a controller final row names 0 of a 2 shortfall      (truncate and rotate both)
```

The tail knew it had started over, so it could have withheld the verdict. The trace directory is a read-write bind,
so a sandbox can replace the ledger. Walk: 37 of seeds 0-999 red with the keep-out released (`python3 -m tests.jobserver_harness 0 1000 --release UX-1642`, at 9069a0b7b); an acquire erased before any tail read it is `UX-1643`'s, not this row's.

## Decomposition

surfaces: `tools/jobserver/audit.py` (`_HolderTail.refresh`), the controller's and broker's final rows
guards: both `test_1642_*` pins, flipped; the walk with its keep-out released
gap: keep the read holders across a restart, or read the books unknown and name it
track: bounded

## Required Fix

A tail that starts over keeps the holders it already read, or marks the books unknown and names the restart.

## Out of Scope

The decisions file's truncate (`UX-1545`).

## Acceptance Test

Both `test_1642_*` cases flip from pins to guards, and the walk with the keep-out released is green over seeds 0-999.
