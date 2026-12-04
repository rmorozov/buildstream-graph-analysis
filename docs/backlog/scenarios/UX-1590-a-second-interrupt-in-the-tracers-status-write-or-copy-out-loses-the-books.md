# UX-1590: a second interrupt in the tracer's status write or copy-out loses the books

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1537` | **Found by:** the round-186 breaker (`tracer2.py`, /mnt/project-files/round-186-breaker/) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`UX-1537` holds an interrupt from `pool.stop()` until `_write_pool_status` and `copy_out` ran. A second SIGINT
0-4 ms after the first lands inside those two, which nothing defers: `tracer2.py 1000 0.004 2` left the status files
missing in 87 of 1000 runs, no ledger copy in 7, and a copy with no final row in 13. With only the first signal it
is 0 of 500.

## Decomposition

surfaces: `run_traced_build`'s teardown in `tools/bst_native_build_tracer.py`; `publish_raw_log`'s `PublishInterrupted`
guards: a real second SIGINT at each of the status write and the ledger copy leaves both in the output
gap: `copy_out` is interruptible by design (`UX-157`), and a raw log can take minutes to copy
track: judgement — how long a second Ctrl-C may wait is a product call

## Required Fix

Defer signals over the status write and the small copies (ledger, decisions, invocations); keep the raw log's copy
interruptible as `UX-157` made it, and say on stderr what a second interrupt cut.

## Out of Scope

A third interrupt; SIGKILL.

## Acceptance Test

`tracer2.py` at 1000 runs: 0 missing status files and 0 ledger copies without a final row. Mutation: drop the
deferral (red).

## Outcome
