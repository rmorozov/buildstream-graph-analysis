# UX-1650: a SIGINT between two writes of `_put_tokens` leaves `_send_home`'s books stale

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's breaker pass on the integrated round, 2026-12-04 (`sendhome_sig.py`, `finals3.py`, /mnt/project-files/steward-breaker-2026-12-04/) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

Harness seed 2356 reds on main: a short write lands 1 token in the vault, then a SIGINT raises at the next
`os.write` in `_put_tokens` (`tools/jobserver/_io.py:145`) and `written` is lost; `_send_home` (`_io.py:223`) books
only on return, so `admission.unsent` stays 3 where the truth is 2. A real storm on the main thread
(`sendhome_sig.py`, real FIFO) left the books unbalanced in 155 of 160 interrupts that landed in `_send_home`. The
final rows still withhold (`finals3.py 2356`: `balanced: null`, `unknown: STOP_RAISED`), so the stale figure is read
only by the harness's quiescent books check; the docstring "returned, never raised" is false for `BaseException`.

## Decomposition

surfaces: `_put_tokens` and `_send_home` in `tools/jobserver/_io.py`; the harness's books check
guards: a KeyboardInterrupt after a short write, at each `os.write` of a multi-byte refund
gap: a raise between two writes loses `written`; the harness then counts a stale `unsent`
track: judgement — book per write in the pool, or skip a raised worker in the harness

## Required Fix

Book each landed write before the next one can raise, so `unsent` is true after a `KeyboardInterrupt` out of
`_put_tokens`; or make the harness's books check skip a worker whose stop raised, and say which.

## Out of Scope

The final rows' verdict, which already withholds.

## Acceptance Test

`python3 -m tests.jobserver_harness 2356 2357`: green. Mutation: book after the loop again (2356 red).

## Outcome
