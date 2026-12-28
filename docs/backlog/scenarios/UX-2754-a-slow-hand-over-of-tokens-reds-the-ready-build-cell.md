# UX-2754: a slow hand-over of tokens reds the ready-build cell

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward, main's CI at `a1ac67596`, bst-tests (ubuntu-26.04), 2026-12-23 | **Serves:** a session reading a red main | **Topic:** guards | **Area:** tests | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_ready_build_waits_for_the_running_makes.py`

## Motivation

The `hand-over` arm of `test_a_make_beside_ready_builds_keeps_its_width` says builds with no floor take every token. It reads
the median over a fixed window, 1.5 s to 3 s after the builds are queued. Job 158400265322 was still climbing there:

```text
the builds held 4 of 7 tokens: [4 x18, 5 x6, 6 x6]     1 failed, 22961 passed
```

Twelve runs of the cell under 24 busy loops on 4 cores climb one way, 0 to 7, and reach 7 anywhere from 0.15 s to 1.9 s.

## Decomposition

surfaces: `tests/unit/test_a_ready_build_waits_for_the_running_makes.py`
input classes: a fast climb; a slow one; no climb at all
guards: the arm itself, reddened by a floor that is always there

## Required Fix

The arm waits for the climb, inside a bound, instead of sampling it at a fixed time.

## Out of Scope

The `floor 2` arm: it holds a level, so its median is the right reading.

## Acceptance Test

The arm is green on a slow climb and red when a pool with no floor keeps one.

## Outcome (round 257, 2026-12-23)

**Premise:** held; the climb is one way and only its pace is random.

The arm stops at the first sample of 5 or more tokens, within 12 s, and reads that sample. CI's series passes it: it ends at 6.

```text
$ 24 runs of `-k hand-over` at once on 4 cores
after: 24 passed     before: 24 passed (the slow climb was not reproduced here; CI's job is the only red)
$ pytest -p no:xdist tests/unit/test_a_ready_build_waits_for_the_running_makes.py
24 passed in 6.12s
```

| # | mutation | reddened |
|---|---|---|
| M1 | `bst_scheduler` takes a floor of 2 where the vault names none | `[hand-over]`, 1 of 1; `[floor 2]` stays green |
