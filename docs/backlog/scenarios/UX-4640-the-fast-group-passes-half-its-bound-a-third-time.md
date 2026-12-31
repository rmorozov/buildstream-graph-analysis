# UX-4640: the small tier passes half its bound a third time

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the daily timing run 52965583002 at `98e858139`, 2026-12-31 | **Serves:** a session reading a red main | **Topic:** guards | **Area:** tests | **Shape:** mechanical | **Reading:** container

**Guard:** none — `tools/dev_small_tier.py` in the daily timing job reads CI's record

## Motivation

A new test file joins the small tier by default. `UX-3821` left the tier at 480 s on 2026-12-26 and said it would meet its line in about five days. It did:
the daily run is red at 1,214 s, past half of the 2,400 s bound.

## Decomposition

surfaces: `tests/tiers.py`
inputs: CI's record
track: mechanical

## Required Fix

The files of 5 s and more leave the tier, as in `UX-3821`.

## Out of Scope

The bound. A rule that places a new file by its measured seconds: without it the tier meets its line again.

## Acceptance Test

`dev_small_tier.py` prints a sum well under 1,200 s.

## Outcome (round 376, 2026-12-31)

**Premise:** held. 9 files of 15 s and more went to the large tier and 15 of 5 s and more to the medium one. The ten slowest, alone with one process:

```text
$ python3 -m pytest -q -n0 FILE                                  alone    CI's record
test_the_report_fits_a_budget_per_process.py                     29.8 s   100.1 s
test_the_slots_an_element_held_are_named.py                      74.7 s    87.5 s
test_a_line_of_a_wrapper_waits_a_second_at_most.py               59.7 s    83.7 s
test_a_ctrl_c_that_was_lost_is_told_again.py                     64.2 s    73.1 s
test_a_folder_holds_one_builds_files.py                          44.7 s    48.4 s
test_the_shell_bga_ships_is_linted.py                            34.6 s    34.7 s
test_a_makeflags_word_never_widens_an_ungated_make.py            25.1 s    33.9 s
test_a_line_of_the_client_waits_a_second_at_most.py              29.3 s    33.4 s
test_a_relayed_makes_flags_keep_every_byte.py                    21.0 s    25.4 s
test_a_signal_leaves_nothing_of_ours_behind.py                   14.4 s    15.7 s   medium
$ python tools/dev_small_tier.py
small tier: 920 files, 1203s on CI's record; half the 2400s bound is 1200s       before
small tier: 896 files, 561s on CI's record; half the 2400s bound is 1200s        after
```

| # | mutation | reddened |
|---|---|---|
| M1 | a file listed in both tiers | `test_no_file_is_in_two_tiers`, `test_every_test_file_is_in_exactly_one_tier` |

**Deviation:** the other 14 medium files carry CI's seconds, not timed alone here. The tier grew by about 145 s a day since `UX-3821`, so it meets its line
again in four to five days unless new files are placed by their measured seconds.
