# UX-3390: the observed peak test reads 15 against 16 in a few runs of forty

**Priority:** Medium | **Status:** 🟢 Done | **Found by:** the merge steward, 2026-12-24, bst-tests on ubuntu-24.04, job 159759499224; and UX-3182's third phase, once | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py::test_a_makefiles_own_width_under_a_relay_is_an_escape_at_its_observed_peak`

**Flake:** `tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py`

## Motivation

The test asserts `2 < tools <= row["width_used"] <= 16` and fails with `(15, 16)`: the hook's peak is one under the tool's own.
Alone on 4 cores it failed in 1 of 40 runs at `698d477bb` and in 4 of 40 at `331b4a1c8`, so it is older than the merges between them.

## Decomposition

surfaces: the test; `width_used` of an escape in the tracer; `tools/jobserver`'s peak of a tool log
guards: the test alone, 40 times
gap: two clocks see one job's start and end at different moments, or the hook misses one job; not known which

## Required Fix

Find which one it is from the records of a red run. If a job is missed, the hook's reading is wrong and is fixed there; if the two
logs only order a start and an end differently, the test compares them within what each can see.

## Out of Scope

Any other timing test. Widening the bound without the cause.

## Acceptance Test

The cause is shown on a red run's records; the test passes 200 of 200 alone on 4 cores, and a hook that drops one job of 16 reddens it.

## Outcome (round 328, 2026-12-26)

**Premise:** held; a product fault. No job is missed by the hook: the red run's log has 16 STARTs, 16 ENDs and 16 at once, and the reader said 15.

**Cause:** the streaming reader takes an unended process as dead 1 s (`SLACK`) after the last END under it. A job whose early child had ended and that
then waited 2 s for a token was read as dead from that END on, and its own END later did not bring it back. A report on such a capture gave `width_used`
one too low per quiet job. The red run's log, read with each slack:

```text
slack      none  0.0  0.1  0.5  1.0  1.5  2.0  2.5
before       16   10   16   16   15   15   15   16
after        16   16   16   16   16   16   16   16
```

The slot is now kept open from that END and settled by what the log says next: the job's END, a child, a grandchild, an exec. The same work removed an
over-count of one where a job starts a make late. The named test: 0 of 200 red, 2 at a time, against 1 of 40 before.

**The breaker's two Highs, repaired before the push:** the first form, and a patch of it, counted a job beside the quiet make under it, so a healthy
real `make -j4` read 7 or 8 at once and was named "sandbox over the ceiling" (7 of 7 runs; none now). Main did the same from two levels of make down (8, 12,
16 for 4). The design changed: a make, ninja or samu that is silent is alive until its END, as only a kill keeps it from writing one, and covers its
job; only other processes go quiet. The restarts the patch needed are gone. The breaker's random trees, streaming against whole:

```text
                 1,500 every process ENDs   1,500 with execs   1,000 with 30% never ENDed
main, over/under            130 / 327          253 / 387                 95 / 147
now,  over/under              0 / 163          207 / 241                 11 / 126
```

| # | mutation | reddened |
|---|---|---|
| M1 | main's reader | 19 of the 26 new cells |
| M2 | the slot dropped at the late END, at the END of a held job, at a child's START, at a revival, 4 | `test_a_job_that_is_quiet_past_the_slack_keeps_its_slot`, 1 to 14 each |
| M3 | the ancestors not revived | the same, 2 |
| M4 | a make's late START not marking the job | `test_a_make_started_late_by_a_job_is_counted_by_its_jobs_alone` |
| M5 | a slot settled twice | `test_a_slot_settled_after_its_level_was_read_moves_nothing` |
| M6 | a hook that writes no START for one job of 16 | the named test, 3 of 3: `(15, 16)` |
| M7 | a dropped ghost's open slot left unsettled | none: no row changes, the list of open slots only grows |

| M8 | a silent make read as dead | `test_a_job_over_a_quiet_make_is_that_makes_slot`, `test_a_job_over_two_makes_is_counted_by_their_jobs_alone`, `test_no_random_tree_reads_wider_as_it_streams_than_whole`, 25 in all |
| M9 | the first form; the patch | the same three, 27; the last two, 3 |
| M10 | a revived job's children kept on the released one | `test_a_revived_jobs_late_grandchild_wakes_the_job_once` |
| M11 | a late child given to the pid's next owner | `test_a_late_child_is_not_given_to_the_process_that_took_its_grandparents_pid` |
| M12 | a quiet make that execs into a tool not looked at again, the third pass's one Medium | `test_a_quiet_make_that_becomes_a_tool_with_no_end_is_no_job_for_good` |

**Left:** what the table shows, `UX-3822`. A killed make is kept to the end of its sandbox, about 4 KB each, and a job that outlives it reads one too few.
