# UX-1670: two linear-time guards red under a loaded runner

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the merge steward, PR 372's `test (3.12)` job run 47378419468, twice, 2026-12-04 | **Serves:** R4 | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** runner:test

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

On head b9ada9008 the same job red twice with 15720 passed; the second run's three reds were
`test_32000_arguments_are_read_inside_their_bound[bash-'-j\x0b8']` and `[bash-'-j \t8']` ("bash: past the 8 s
bound") and `test_tools_beside_a_child_that_never_ends_read_in_linear_time` (`{10000: 0.571, 40000: 2.171}`, a ratio
of 3.80 for 4x). PR 374, a superset of that head, ran the same suite green. A wall bound read in a loaded xdist
worker measures the runner, not the scan.

Main's own push run on 39d24fb19 reds the two make-scan cases on 3.11 and 3.14; PR 376's run on 220c1134f reds
them too, with the scan at 1.32 s at merge-base and 1.33 s at head. The same runs red `F_SETPIPE_SZ` with EPERM in
pipe-sizing setups (7 in `test_every_token_write_is_counted`), the user's pipe-page quota, a second load class.

## Required Fix

Read each bound against a baseline timed in the same run (a ratio), or on CPU time, so load moves both sides.

## Out of Scope

The scans themselves. The `F_SETPIPE_SZ` setups, unless they share the fix (skip on EPERM, as UX-213 skips a host gap).

## Acceptance Test

Both files green under `stress-ng --cpu $(nproc)` beside the suite. Mutation: make each scan quadratic (red).

## Outcome
