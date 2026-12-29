# UX-4261: a late wake-up reds the test of who paid for whom

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** main's run on `b2c03797a`, job 162653130141 (Python 3.11), 2026-12-29 | **Serves:** a session reading a red main | **Topic:** guards | **Area:** tests | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_a_shared_build_is_no_files_seconds.py`

**Flake:** `tests/unit/test_a_shared_build_is_no_files_seconds.py`

## Motivation

`test_a_run_says_what_each_test_paid_for_others` (`UX-3820`) sleeps for real, 0.15 to 0.6 s, and compares the seconds a run recorded, rounded to 0.1, for equality:

```text
{'test_two[b]': [('shared_page_s', 0.5), ('wide_fixture_s', 0.5, '...::outer[1]')]} != {'test_two[b]': [('shared_page_s', 0.5), ('wide_fixture_s', 0.4, '...::outer[1]')]}
```

A sleep of 0.4 s that ends 50 ms late reads 0.5. The shared page counted in the fixture as well would have read 0.9, so nothing was attributed wrongly.

## Decomposition

surfaces: the test's own cell
inputs: a sleep that ends late; each wrong attribution of `UX-3820`
track: bounded

## Required Fix

The test's result does not depend on when a sleep ends, and each wrong attribution it caught still reds it.

## Out of Scope

`tests/conftest.py` and `tests/pages.py`: what they measure is right.

## Acceptance Test

A cell whose sleeps end 60 ms late passes, where the old one fails; `UX-3820`'s M3 and M4 mutations red the test.

## Outcome

The cell now runs on its own clock, which only its sleeps move, so the seconds are compared exactly and not rounded. A wider tolerance was the other way: it would have let small wrong sums pass.

```text
$ python3 -m pytest -q tests/unit/test_a_shared_build_is_no_files_seconds.py
6 passed in 1.86s
the 0.4 s sleep made 60 ms late, the old test       1 failed
every sleep made 60 ms late, the new test           1 passed
```

| mutation | reddened |
|---|---|
| an inner fixture counted in its outer one; a session one as a file's; a page unsaid | the test, each |
| a page built through `import pages` unsaid; the parameters of the fixtures asked for unsaid; a page before a fixture taken off it; a page inside one not taken off | the test, each |
| a fixture's inner ones taken off one too few | the test |
| a page read 40 ms too long, which the rounding hid | the test |
| fixtures timed by another clock than the pages | the test |

**Not covered:** the late wake-up on the runner is read from the numbers, not seen: the job kept no trace of its scheduling.
