# UX-2410: a test file a pull request adds first meets load and the floor Python on main

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the workflow review of 2026-12-19 and its advisor pass (Ruslan's thread "Review agentic workflow cost and speed"; doc https://claude.ai/artifact/4Tzjvg2kazhEvMBWofGuou) | **Serves:** main's push runs, which every lane's catch-up reads | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the pull request runs `test (3.12)` once, on an idle runner

## Motivation

13 of 35 CI runs on `main` failed between 2026-12-06 and 2026-12-19 (`gh api .../actions/runs?branch=main&event=push`).
Grepping `FAILED tests/` in each failed job's log, per red run:

| file | red runs | closed since by |
|---|---|---|
| `test_a_minted_pools_books_hold_under_every_fault.py` | 6 (five tests on 3.11 in two of them) | UX-2002, UX-2181, UX-2310 |
| `test_a_makes_own_width_is_a_ceiling_inside_the_pool.py` | 3 | not traced |
| a file the merged pull request itself added (#427: float `sum()` on 3.11, an fd count) | 1 | #433 |
| one file each, five files | 4 | UX-1996 and UX-2003 among them |

Each was repaired after it reached main, a row and a round at a time (rounds 212, 220, 229, #433). 7 of the 13 failed
only in cells the pull request does not run; the rest are load- or timing-shaped tests that passed once on the way in.

## Decomposition

surfaces: `.github/workflows/ci.yml` (a `new-tests` job), `tools/dev_touching.py` or a sibling that lists the test files a diff adds or changes
guards: a diff that adds a test failing one run in ten; a diff that adds a test using a 3.12-only call
gap: admission is one run, one Python, no load
track: judgement

## Required Fix

On a pull request, the test files the diff adds or changes run on the floor Python as well, and repeat N times beside
CPU burners (N and the burner count measured against the six files above, on their pre-fix commits). The whole suite
stays on the primary Python alone.

## Out of Scope

The full matrix on pull requests (`test (3.11)` ran 79 min on main); deflaking any one file; branch protection (UX-2411).

## Acceptance Test

Replayed on the pre-fix commits of UX-2181 and UX-2002, the job reds on both; with the repeat count set to one and the
floor leg removed, it passes both. Its wall on a diff touching three test files is pasted.
