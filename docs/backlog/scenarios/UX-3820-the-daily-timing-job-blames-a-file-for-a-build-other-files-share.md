# UX-3820: the daily timing job blames a file for a build that other files share

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the daily timing job, red in 3 of its last 5 scheduled runs; round 328 | **Serves:** a session reading a red main | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_shared_build_is_no_files_seconds.py`

## Motivation

The tier gate sums each file's test seconds and reds when a file is slower than CI's record twice in a row. Two reds, on files nobody had changed:

```text
run 51050681936, 2026-12-22   test_the_ready_queue_asks_what_it_counts.py   70.0 s against  4.0 s recorded
run 51779444074, 2026-12-25   test_the_view_parses_nothing.py               18.4 s against 10.9 s recorded
```

The first builds a page that the session shares (`UX-1349`): the test that asks first pays for it, and CI's five samples of the file run from 4.4 s to 64.4 s.
The second has a module fixture of 3 s here, which xdist sets up once on each worker that got one of the file's tests.

## Decomposition

surfaces: `tests/conftest.py`; `tests/pages.py` `_shared`; `tools/dev_tier_drift.py` `measured`
inputs: a shared page; a module fixture on one worker and on two; a session fixture; a fixture that got slower
track: judgement: what is a file's own

## Required Fix

A file's seconds do not depend on where xdist put its tests, and a fixture or a test that got slower still shows.

## Out of Scope

The record's own medians: they follow as CI records again. Two workers that build one shared page at once.

## Acceptance Test

Both files measure the same alone and split over workers; a fixture that got slower is counted; dropping either subtraction reddens it.

## Outcome (round 328, 2026-12-26)

**Premise:** held. A test's case in the junit now says what it paid for others, and `measured` takes it off: a page or a fixture the session shares is
no file's, and a module fixture set up on several workers counts once, at its slowest, for each set of its parameters and of those it asks for.

```text
                                                    summed    measured
test_the_view_parses_nothing.py, 4 workers          14.0 s       5.1 s     (alone: 5.1 s)
test_the_ready_queue_asks_what_it_counts.py, 2      65.3 s       5.6 s     (both workers built the page)
```

| # | mutation | reddened |
|---|---|---|
| M1 | a page not taken off | `test_a_files_seconds_do_not_move_with_the_placement[with a shared page]` |
| M2 | a split fixture counted twice; never counted, 2 | the same, `[on two]`; 5 cells |
| M3 | an inner fixture counted in its outer one; a session one as a file's; a page unsaid, 3 | `test_a_run_says_what_each_test_paid_for_others`, 1 each |
| M4 | the verifier's: a page built through `import pages` unsaid (33 files import it so); a fixture over a parametrized one counted once for all; one asked for by `getfixturevalue` counted twice; a page before it taken off it, 4 | the same, 1 each |

**Left:** a session fixture or a shared page that got slower is no file's, so this gate does not show it.
