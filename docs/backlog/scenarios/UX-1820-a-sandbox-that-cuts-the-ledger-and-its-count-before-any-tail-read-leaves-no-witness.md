# UX-1820: a sandbox that cuts the ledger and its acquires count before any tail reads them leaves no witness

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1665` | **Found by:** round 202's UX-1665 track (walk seed 974 under the new `_erase` count cut) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`UX-1665` names an erased acquire by the most count any tail has read. When a sandbox truncates the ledger and
unlinks or truncates `<ledger>.acquires` before any tail read the count since the erased rows landed, nothing holds the
lost number, and later acquires regrow the count past the floor:

```text
$ python3 -m tests.jobserver_harness 974 975 --release UX-1820      # round 202's head
974 Violation: a controller final row names 0 of a 2 shortfall
```

The walk keeps it out under the label `UX-1820` (`_erase`, per client whose own count byte no tail read).

## Decomposition

surfaces: `_count_acquire` and `_acquires_landed` in `tools/jobserver/_io.py`; `_HolderTail.refresh` in `tools/jobserver/audit.py`
guards: seed 974 released from `kept_out`
gap: both witnesses live in a directory the sandbox can write
track: judgement - where a witness the sandbox cannot cut lives (a count kept by the broker in memory, or outside the sandbox's binds)

## Required Fix

An acquire whose row and count byte were both cut before any read still makes the final row read `balanced: None` with a reason.

## Out of Scope

A sandbox writing chosen bytes into the count.

## Acceptance Test

Seed 974 green with `UX-1820` out of `kept_out`; `python3 -m tests.jobserver_harness 0 2000` 0 red. Mutation: the witness read from the sandbox-writable count again (974 red).
