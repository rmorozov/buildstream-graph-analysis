# UX-2697: the minted pool's stop bound reds with the delay in neither make nor its tree

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the red runs of 2026-12-20 to 12-22, read in round 252 | **Serves:** a session reading a red run | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_minted_pools_books_hold_under_every_fault.py`

## Motivation

`J4` bounds a stop handshake by one tick plus make's own stall and its tree's run queue (`UX-2002`, `UX-2184`). Since the
last of those landed it has redded four cells in three CI runs, and the subtracted terms do not explain the wait:

| job | cell | waited | make's stall | run queue |
|---|---|---|---|---|
| 156222409199, a pull request | 4.3 held reading its copies back, stall (ceiling) | 1.0623 s | 0.0290 s | 0.0018 s |
| 157450842085, a dispatch | 4.4.1 chain-wrap, R1 held across top's stop, SIGKILL (ceiling) | 1.0488 s | 0.0188 s | 0.0012 s |
| 157450842085, a dispatch | 4.4.1 after the spawn, stall (adaptive) | 0.0806 s | 0.0018 s | 0.0001 s |
| 158207919829, main's 3.14 at `25f6d2875`, green on a re-run | 4.3 between seed bytes 1, stall (adaptive) | 0.0447 s | 0.0023 s | 0.0090 s |

Two waits sit at 1.05 s, on both makes. A spread runner delay has no reason to repeat a figure; a one-second timer has.

## Decomposition

surfaces: the handshake's waits in the gate and the relay; `J4`'s bound in the test
inputs: a held copy; a killed relay; an adaptive and a ceiling arm; a loaded runner
gap: a real one-second fallback in the stop would read as a flake
track: judgement

## Required Fix

Name what make waits on for that second. A timer in the product that a stop can meet is a defect to fix there; a delay
of the runner's is a third term for the bound to subtract.

## Out of Scope

The spent pipe pages, which `UX-2435` closed.

## Acceptance Test

The cells above in a loop beside load, with the wait attributed for each red, or none red.

## Decision

There is no hidden timer. The second is the gate's own `ANSWER_MS`: in both 1.05 s cells the test holds the relay, so the
bound is already 1.010 s, and the excess is 20 to 70 ms in all four readings. What make waits on is the disk. Inside the stop
the relay appends ledger rows and make writes its "did not answer" line, both on the runner's ext4. So the cells keep the
ledger and stderr in memory (`/dev/shm`) and copy them back to be read. A red also names each of make's calls over 15 ms.

## Outcome

200-byte appends beside one disk writer: ext4 141 of 7,376 over 10 ms, the longest 59.1 ms; tmpfs none, the longest 2.5 ms.
A scratch ext4 frozen for 60 ms in every 90, the stall cells of the table on it and then off it:

```text
on it    3 of 6 red: 4.3 held reading its copies back 1.0523 s; 4.4.1 the same 1.0425 s; 4.4.1 after the spawn 0.0838 s
off it   6 of 6 green, the same disk freezing beside them
```

Those are CI's figures (1.0623, 1.0488, 0.0806 s) with the same small stall and run queue beside them.

| mutation | reddened |
|---|---|
| `_no_disk` answers the slow disk | 3 of 6, above |

**Not covered:** a host with no writable `/dev/shm`, where the files stay in the temp directory. **Deviation:** CI's four
reds themselves were not traced; the cause is the one mechanism that reproduces their numbers.
