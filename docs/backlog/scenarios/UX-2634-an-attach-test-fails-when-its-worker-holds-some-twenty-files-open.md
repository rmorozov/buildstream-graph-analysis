# UX-2634: the attach tests fail when their pytest worker holds some twenty files open

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** PR #464's CI, suite (2) at `817f0c0e2`, 2026-12-23 | **Serves:** a session reading a red pull request | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_make_that_mints_its_own_pool_is_fed_from_ours.py`

## Motivation

Six attach tests red in one shard, green alone: `assert os.read(dr, 1) == b"r"` read nothing. `_attach` moves four pipe
ends through fds 40-43 in the child. A worker with some twenty files open has its pipes on those numbers, so one move
closes the next one's source. Which worker that is changes with the shard plan, so any pull request can meet it.

## Decomposition

surfaces: `_attach` in `tests/unit/test_a_make_that_mints_its_own_pool_is_fed_from_ours.py`
input classes: pipes below 40, pipes across 40-43, pipes above
journey: none
guards: the relay starts with the pipes placed across 40-43

## Required Fix

The child copies its four ends onto fds the kernel says are free.

## Out of Scope

Which earlier test in the worker leaves files open.

## Acceptance Test

With /dev/null held until the pipes sit across 40-43 the relay starts and its tokens come home; the fixed numbers redden it.

## Outcome (round 255, 2026-12-23)

**Premise:** held. Files held by a plugin before the test, `-p no:xdist -k 'holds_no_pool_ctl_done and 012'`:

```text
held    10    20    24    26    28    30    40
before  pass  pass  FAIL  FAIL  pass  pass  pass
after         pass  pass  pass
```

| # | mutation | reddened |
|---|---|---|
| M1 | the fixed 40-43 back in place of `F_DUPFD` | 2 of 19 |

Deviation: none.
