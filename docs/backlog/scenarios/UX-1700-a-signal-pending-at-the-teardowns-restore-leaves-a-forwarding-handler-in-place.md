# UX-1700: a signal pending at the teardown's restore leaves a forwarding handler in place

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the round-193 breaker (`maskstorm.py`, `dense.sh`, /mnt/project-files/round-193-breaker/) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`_given_back` (`tools/jobserver/shutdown.py`) gives the mask back, then restores SIGINT, SIGTERM and SIGHUP in that
order. A SIGINT pending from the block raises at the next `signal.signal` call, so the later signals keep a closed
guard's `_on`, which forwards to the handler it replaced. `maskstorm.py` (caller handler on all three, caller mask
{SIGUSR1}, 300000 guarded blocks, a dense SIGINT-only storm): 81909 of 300000 blocks end with SIGHUP still `_on`
(67653 SIGTERM too). On base 02686548 it was 21094 of 300000, under a different delivery rate (291035 vs 397788
signals). The mask came back exactly in every block, and nothing was lost: each forward reached the caller's handler.

## Decomposition

surfaces: `_given_back` in `tools/jobserver/shutdown.py`
guards: a SIGINT pending, or arriving, while the handlers are restored
gap: the restore stops at the first raise; what it left forwards rather than being the caller's own
track: judgement — mask during the restore, or restore in a `_completed` loop

## Required Fix

After `_teardown_signals` ends, each of SIGINT, SIGTERM and SIGHUP is the caller's own handler, under any SIGINT
storm on the main thread.

## Out of Scope

A second thread taking the signal (`UX-1649`).

## Acceptance Test

`maskstorm.py` under `dense.sh PID INT 20`: 0 of 300000 blocks end with `_on` installed. Mutation: restore without
the fix (red).
