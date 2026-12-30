# UX-4282: a wrapper's second ends early when the machine's uptime gains a digit

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 351's pull request on `4a937a084`, job 162936793687 (Python 3.11), 2026-12-30 | **Serves:** R2, and a session reading a red pull request | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_a_line_of_a_wrapper_waits_a_second_at_most.py`

## Motivation

A line of a wrapper waits a second at most for room on stderr (`UX-3960`). `test_a_wrappers_lines_share_one_second_in_any_shell[busybox]` saw it wait less, in 1 of 10 repeats:

```text
AssertionError: 0.5801589689999673
```

`bga_within_a_second` reads `/proc/uptime` as one number: a 1, the seconds, the hundredths. From 999.99 to 1000.00 that is 199999 to 1100000, so 9,000 s have passed at once. The same with an uptime that a test moves, over 8 lines:

```text
uptime from   500.00   waited 0.99 s
uptime from   999.42   waited 0.56 s
uptime from    99.60   waited 0.38 s
```

The line is lost, and the wrapper says nothing more, though its reader had up to a second. 689 runs beside 6 busy processes, at an uptime that gained no digit, never waited under 0.9 s.

## Decomposition

surfaces: `tools/jobserver/client/wrappers/_common.sh`
inputs: an uptime that gains a digit; hundredths of `08`; an uptime that is empty, has no point, or is no number
track: bounded

## Required Fix

The time between two readings is right whatever their number of digits. An uptime that is not `N.NN` counts as none.

## Out of Scope

The count that ends the wait where there is no `/proc`.

## Acceptance Test

With an uptime that goes from 99.6 or 999.5 on, eight lines wait over 0.9 s in each shell. Mutation: the seconds and hundredths as one number (red).

## Outcome (round 351, 2026-12-30)

The seconds times 100 and the hundredths are added. A made-up uptime goes to the count, as a missing one did.

```text
$ python3 -m pytest -q -n4 tests/unit/test_a_line_of_a_wrapper_waits_a_second_at_most.py
64 passed in 18.93s
```

| mutation | reddened |
|---|---|
| the two as one number, as before | 8 of 12 |
| the hundredths read as octal | 12 of 12 |
| any uptime is taken for a number | 2 of 16: bash and busybox hold the tool on `12` |

**Not covered:** the runner's uptime at that moment is not in its log. The job had run 8.5 min, so the machine must have been up for 8 min before it; the 0.58 s is what such a crossing gives.
