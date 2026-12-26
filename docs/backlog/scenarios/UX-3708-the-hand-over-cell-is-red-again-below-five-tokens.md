# UX-3708: the hand-over cell is red again: the builds held 4 of 7 tokens

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward, main's CI at `c6c5adabb`, bst-tests (ubuntu-26.04), 2026-12-25 | **Serves:** a session reading a red main | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_ready_build_waits_for_the_running_makes.py`

## Motivation

`test_a_make_beside_ready_builds_keeps_its_width[hand-over]`, the cell with no floor, failed in job 160046145912: "the builds held 4 of 7 tokens",
where it needs 5 within about 12 s. `UX-2754` made that cell wait for the climb and closed on 24 green runs, so a longer wait was not the whole answer.
`bst_scheduler.py` and the test are the same at `698d477bb` and `c6c5adabb`, and there the steward's container passed 24 of 24, 8 at a time.
The cause is not known.

## Decomposition

surfaces: `tests/unit/test_a_ready_build_waits_for_the_running_makes.py`; `tools/jobserver/bst_scheduler.py` or the pool if the climb stops for a reason
gap: the failure prints the samples and not who holds the other tokens
track: judgement

## Required Fix

Say why the climb stopped at 4: a make that keeps its tokens, a build that did not ask, or a runner slower than the bound. Fix that one.

## Out of Scope

A lower number, or a longer bound with no cause named.

## Acceptance Test

The cause is reproduced on demand, and the cell is green on it 24 times after the fix.

## Outcome (round 328, 2026-12-26)

**Premise:** held; the test, not the pool. With no floor a build takes a token only in the microseconds between a make's write and its next read, so how
far the builds climb is chance. The same scene with its series printed, 24 runs of 6 s, 12 at a time: one stayed at 4, one reached 5 only at 2.8 s.
No client keeps its tokens, and no build fails to ask.

The cell with no floor now runs beside a client that rests: it holds every token it could read for 50 ms, leaves them all in the pipe for 10 ms (under a
grace), and reads again. The builds must reach all 7. The cell with a floor of 2 keeps its real make.

```text
no floor, 12 at a time                     0 of 48 red
floor 2, 12 at a time                      0 of 24 red
the whole file, beside 12 busy processes   0 of 12 red
```

| # | mutation | reddened |
|---|---|---|
| M1 | a floor of 2 where none is named | `test_with_no_floor_the_ready_builds_take_every_token_a_client_rests`: 1 of 7 |
| M2 | no floor where one is named | `test_a_make_beside_ready_builds_keeps_its_width`: 7 of 7 |
| M3 | the verifier's: the client that rests leaves at once | the no-floor cell: "the client left" |
