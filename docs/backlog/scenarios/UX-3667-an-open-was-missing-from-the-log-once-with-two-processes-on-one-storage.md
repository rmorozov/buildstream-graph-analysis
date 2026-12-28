# UX-3667: an open was missing from the log once, with two processes on one storage

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the merge steward, 2026-12-25, CI on PR 540 (suite 1, job 159932307728, head `5c041c0b8`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Flake:** `tests/unit/test_an_open_is_recorded_whoever_is_in_the_hook.py`

**Guard:** `tests/unit/test_an_open_is_recorded_whoever_is_in_the_hook.py`

## Motivation

`test_two_processes_on_one_storage_are_both_recorded[relative]` failed once in CI with `1 gone, 0 nobody opened`: `/usr/c00830` was opened and is
not in the log. That pull request does not touch the hook. On main `575cab9e8` here it failed 0 of 160 runs, five attempts in each: 40 alone, 120 ten
at a time. The cause is not known. A lost open can make a dependency that was used read as never opened.

**Second sighting**, 2026-12-25, main `aa8cbf58f`, bst-tests on 24.04, job 160230973669, the same test and case: 4 of 4,000 opens gone. Its commit does not touch the
hook. Here 0 of 72 runs, 12 at a time.

**Third sighting**, 2026-12-26, PR 554 at `2ca400aa1`, suite (2), job 160568942255, Python 3.12, the same case: 2 of 4,000 opens gone, both the child's.

## Decomposition

surfaces: `tools/native_trace/hook.c` (the shared table of names a sandbox's processes write)
inputs: two processes on one storage, relative and absolute names, a loaded 4-core runner
gap: a rare loss, seen twice, with no reading of where the row went
track: judgement — the cause first

## Required Fix

The loss is reproduced and its cause named; then an open is in the log or counted as lost.

## Out of Scope

A retry in the test.

## Acceptance Test

A pause at the step found red before the fix and green after; the test 0 of 500 under load.

## Outcome (round 328, 2026-12-26)

**Premise:** held, and milder than feared: the open was counted, not lost in silence. In every red run the opens gone equal the row's `dropped`.

**Cause:** `t_in_cwd`, the hook's mark that a thread is asking for its directory, was two words, a level and then an address. Two processes on one
thread-local storage each read half of the other's, saw a third level, and the open was counted in place of named. Only a relative open asks, and both
CI sightings are relative ones. It is one word now, the address with the level in its two low bits.

```text
runs of 4,000 opens by two processes on one storage, 8 at a time      red
main's hook                                                            0 of 200
main's hook, a pause between its two stores (2,000 turns)             34 of 60
this hook, the same pause at each step                                 0 of 200, three times
this hook, no pause                                                    0 of 500
```

| # | mutation | reddened |
|---|---|---|
| M1 | the two words back, the pause kept | `test_two_processes_on_one_storage_are_both_recorded[waiting between the steps]`: "11 gone, 11 of them counted" |

The cell runs 20 times under the pause; M1 alone gave 8, 14 and 17 red of 20. Its message now says how many of the gone were counted.
**Left:** two sharers whose signal handlers both nest inside the question still reach a third level, and that open is counted. Two that open from different
stack depths still lose names, as on main: `UX-3824`.
