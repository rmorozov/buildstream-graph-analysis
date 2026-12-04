# UX-1649: a SIGINT storm with a second thread alive leaves the teardown's mask blocked

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1535` | **Found by:** the round-186 breaker, pass 6 (`restore5.py`, `restore6.py`, /mnt/project-files/round-186-breaker/) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`_teardown_signals` blocks SIGINT, SIGTERM and SIGHUP on the main thread while it swaps the handlers. A signal the
kernel hands to another live thread still runs its Python handler on the main thread, so a storm can cut the entry
after `SIG_BLOCK`, then cut `_given_back` on its first line or inside its `SETMASK`. `restore5.py 20000 0` with an
idle daemon thread: the mask stayed blocked in 38 of 80000 blocks; with no second thread, 0 of 20000. A blocked
mask outlives the teardown: once the other threads exit, Ctrl-C is never delivered.

## Decomposition

surfaces: `_teardown_signals` and `_given_back` in `tools/jobserver/shutdown.py`
guards: a continuous SIGINT storm from another process with a live daemon thread leaves the caller's mask as it was
gap: any Python-level mask-back has a bytecode window an async exception can cut; the row narrows it, it cannot close it
track: judgement — where the remaining window may sit, and whether to keep masking at all

## Required Fix

Give the mask back in the entry's own `finally` right after the swap, and retry the mask-back in `_given_back` the
way `_completed` retries a close; measure what window remains and name it in the Outcome.

## Out of Scope

The forwarding chain's growth over repeated cut teardowns (depth 25 after 6000 storm blocks, `chain.py`); a
`RecursionError` seen once in a 20000-block run, not separated from the probe.

## Acceptance Test

`restore5.py 20000 0`, four runs: 0 blocked masks. Mutation: drop the retry (red).

## Outcome
