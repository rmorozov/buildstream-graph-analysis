# UX-1824: a three-signal storm cuts the teardown's entry swap with a second thread alive

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** `UX-1700` | **Found by:** round 202's teardown track and its verifiers | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — read again on `e9256cf33` and gone; no code changed here

## Motivation

`_teardown_signals`' own entry retry (shutdown.py, the swap loop) can be cut after a partial swap when a second
thread takes the signals, leaving SIGINT on an open `_on` recorder: 25 of 191 storm runs at round 202's head, 26 on
973fd4d6, under a continuous SIGINT/SIGTERM/SIGHUP storm in second-thread mode. A recorder no one reads swallows Ctrl-C.

## Decomposition

surfaces: `_teardown_signals` in `tools/jobserver/shutdown.py`
guards: `tests/checkpoint_walk.py`'s storm mode with all three signals, second thread alive
gap: the swap's retry restarts the order, and every try can be cut
track: judgement

## Required Fix

After a teardown under any three-signal storm with a second thread alive, no open recorder is left installed.

## Out of Scope

SIGKILL.

## Acceptance Test

The walk's three-signal storm in second-thread mode: 0 of N runs leave an open recorder. Mutation: drop the fix (red).

## Outcome (round 325, 2026-12-26) — 🟢 Done

No longer happens on main. No code changed in this round, so no mutation.

Read again on `e9256cf33` (gone): checkpoint walk of _teardown_signals, SIGINT/TERM/HUP storms, second-thread mode, on main (no owner and under capture_owner). The walk cannot cut inside the one C call (UX-2287).

```text
bare 0 of 612 runs leave an open recorder installed
owned 0 of 236 runs leave an open recorder installed
```

Control: same script on a git archive of 4bb8be2c9 (round 202): bare 24 of 532 runs leave one
