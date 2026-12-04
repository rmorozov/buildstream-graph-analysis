# UX-1644: the harness interrupts only before a syscall, never after one completed, and faults no requests file, so a token held in a local when Ctrl-C lands and a truncated requests.jsonl go unreached

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1640` | **Found by:** the round-191 breaker on bfe589739 | **Serves:** R4, R5 | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`UX-1640`'s `interrupt` fault raises `KeyboardInterrupt` in place of the parked call. CPython also delivers it after a
read returned, with the byte consumed and the result lost. A blocked `os.read` on a pipe, a byte written and SIGINT
sent in the same instant, 400 trials on this host:

```text
399 KI; got=None; left in pipe=0
1 KI; got=b'+'; left in pipe=0          400 of 400: the byte consumed when the interrupt lands
```

The same schedule in the harness - one grant in a.bst's admission proxy, its shim killed, an interrupt at the stop's
read in `_drain_into_unsent` - is green with the harness's placement and red with the read first:

```text
interrupt before the read: CLOSE green
interrupt after the read:  books {'V': 2, 'P': 0, 'H': 0, 'U': 0, 'D': 0, 'O': 0, 'X': 0, 'MS': 0} sum to 2, pool 3
```

`file_fault` changes the ledger and decisions files only, so the admission broker's `requests.jsonl` is never
truncated; `UX-1645` is what a truncate there does.

## Decomposition

surfaces: `tests/jobserver_harness.py` (`_park`'s interrupt, `_world_step`'s file targets)
guards: the walk with each new placement on; a pin per still-open row it finds, kept out by that row's signature
gap: no interrupt after a completed syscall; no file fault on the requests file
track: bounded

## Required Fix

Tests only. An `interrupt-after` placement at the read and write sites (the call lands, then `KeyboardInterrupt`), and
`requests.jsonl` among the walk's file-fault targets. Each defect they reach is filed and pinned, kept out by its own
signature, as `UX-1640` did.

## Out of Scope

Fixing what the new faults find (`UX-1645` and any new row).

## Acceptance Test

Make the after-placement land before the call: a pin it reaches passes (red). Drop the requests file from the targets:
the reach test's `truncate requests` count is 0 (red). The walk stays green over seeds 0-19 at the tier and 0-999 by
hand.
