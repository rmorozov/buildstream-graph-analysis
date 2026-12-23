# UX-2697: the minted pool's stop bound reds with the delay in neither make nor its tree

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the red runs of 2026-12-20 to 12-22, read in round 252 | **Serves:** a session reading a red run | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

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
