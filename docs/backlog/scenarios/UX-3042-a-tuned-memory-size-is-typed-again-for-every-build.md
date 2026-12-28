# UX-3042: a tuned memory size has to be typed again for every build

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** UX-3041 | **Found by:** the owner (round 273) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_pool_is_sized_from_earlier_captures.py`

## Motivation

The owner's third layer, 2026-12-23: a profile tuned on history, beside a good enough starting point. `UX-3041` gives the numbers;
each capture still needs them typed, and a full build and an incremental one need different ones.

## Decomposition

surfaces: `tools/bga_snapshot.py` (the flag), `bga/correlate.py` (the sidecar), `tools/native_trace/slot_memory.py` (the rows)
guards: a profile is read only when asked for; a build that disagrees with it is never widened
gap: the numbers have no file and no reader
track: judgement

## Required Fix

A flag, off by default, that sizes the pool from what earlier captures measured. A build that disagrees with them never gets a wider pool than
the default's.

## Decision

```text
Route:     `bga snapshot --jobserver-fit`. No new file to keep: the store already holds the captures, so each one's small sidecar
           (`plane2-resource.json`) gains the job sizes of every element, and the next snapshot reads those of the same command, back to
           the last full one and at least 20, 100 at most.
           For each element the n-th largest job is the largest n-th over those captures. One must be a full, finished build with every
           size known: a job no capture ran is in none. `UX-3041`'s sum on that is the pool's ceiling, where less than the one typed.
           A job past all the memory free is left out and named: no ceiling holds it, and the others still need theirs.
Proof:     The ceiling is all that changes and it is only lowered. The pool's own memory limit (`UX-2667`) stands as without the flag.
Rejected:  `UX-3041`'s slot size beside the ceiling: under 4 GiB it trusts the number of jobs as well as their sizes, and needs the gate
           to notice a build that has more. Of 118 random builds it changed one time by 2% and no kill (## Outcome).
           A profile file (it would need its own rule for which build may overwrite it). One profile for full and one for incremental builds:
           which elements an incremental one builds is not known before it. Going back to the default's pool on a surprise: that widens it.
           Widening as the heavy elements end, the architect's model of 165 builds (1.23 of the default's time for 1.33): what proves
           that an element ended is open, a pid that is gone may only be between two sandboxes. Not built.
```

## Out of Scope

Turning it on by default. `bga capture run`, which has no store of earlier captures. Widening as the heavy elements end.

## Acceptance Test

With no flag, no history is read and the pool is the default's. With it, a build like the captures keeps the advised width, and one with a
job past them is never given a wider pool for it (container).

## Attacks

Two breaker passes: three new Highs on the first form, none on the fixes. The drivers are in `memory-gate-round-273/layer-3/breaker/` on the project drive.

| # | input | that form | now |
|---|---|---|---|
| 1 High | a real 4 GiB cgroup whose page cache was read twice (`cg.py`) | read 0.96 GiB free for the gate's 3.89: no ceiling | the gate's own reading; `UX-3041`'s header too |
| 2 High | 15 kinds of damaged file in one snapshot (`dmg.py`) | a traceback, the build never started | that snapshot is passed over |
| 3 High | one job of 116 GiB in an incremental capture; a 60.5 GiB link on 64 GiB (`lost.py`, `past.py`) | no ceiling: killed 3 of 3 | 1 of 32 and 1 of 16; a job past the memory is left out |
| 4 Medium | compiles known, then five links that no capture saw, 58 / 16, 36 seeds (`inv2b.py`) | the flag alone dies in 9, the default alone in 7 | stays, below |
| 5 Medium | six elements under one name (a project's `build-root`), each link growing in another capture (`coll.py`) | 26 of 32, killed 3 of 3, as the default | a capture with a large job under such a name is not a full one, and in another each capture's counts as its own |
| Low | free memory unknown or 0; a trace cut by a full disk | "the default pool fits" | said so; not a full one |
| 2.B Medium | a FIFO in place of a capture's file (`odd.py`) | the build waits for ever | passed over |
| 2.C Medium, older | a `run-context.json` whose outcome is a string, or nested too deep, with the flag or without | a traceback from the baseline's choice | no baseline |
| 2 Low | 300 captures of 1,000 elements and no full one (`long.py`) | 5.5 to 29 s | 100 at most, each parsed once |
| 2 Low | one job from a larger host makes the ceiling 1 (`lost.py`) | not said why | the line names the largest job counted; it leaves with the window |
| 2 Low | rows smallest first; a later full capture without a size (`race.py`) | read short; not said | passed over; said |
| 2 Low | the header's `mem_bound_by` is still of the reading without page cache | - | stays: nothing reads it beside `mem_headroom_kb` |
| Low | the store's listing parses the sizes too: 1.5 MB, 15 ms a snapshot at 1,000 elements of which 30% are large | - | stays |

4 stays: the default pool sometimes has nearly run out and narrowed below the ceiling just before the unseen links come, where the pool with a
ceiling never had the scare. The ceiling is not wider; that build's luck is. Over the breaker's random builds with unseen jobs: 18 killed, the default 38.

## Outcome (round 292, 2026-12-24) — 🟢 Done

**Premise:** held, and the numbers needed no file of their own: the store has the captures. What was missing is which element a size was of.

### The gap and the close, measured

The real `PoolController` on a scripted host, 118 random builds in which the advice applies, 28 to 118 GiB and 16 or 32 slots
(`memory-gate-round-273/layer-3/sim3.py 2000 2200`, then `sim4.py`). Each is recorded, then run again in another order. "More" is the same
build with one element given four times its large jobs, which its history does not show.

| pool | same build: killed | median time / mean | more: killed | killed where the default lives |
|---|---|---|---|---|
| the default (`--jobserver auto`) | 26 | 1 | 42 | - |
| `--jobserver-fit` | 0 | 1.36 / 1.55 | 9 | 0 |
| and the slot size, never under 4 GiB | 0 | 1.36 / 1.55 | 9 | 0 |
| and the slot size as advised | 0 | 1.36 / 1.55 | 9 | 0 |

The time is over the builds that the default finishes. The last two rows were built and dropped: one of 118 builds differed, by 2%, and the
last needed the gate to watch for more jobs than the history has.

### Mutations verified red and reverted (63)

| mutation | reddened |
|---|---|
| the first capture's sizes for the largest; a missing rank read as huge | `test_every_captures_own_jobs_fit` |
| a rounded size taken as it is, a job past the memory kept, no floor of 1, no cap at the slots | `test_a_job_the_memory_cannot_hold_leaves_the_others_their_ceiling` |
| no reserve | `test_the_ceiling_is_the_one_the_finding_advises` |
| an element's jobs counted once, unsorted, or a lost size under no element | `test_a_capture_keeps_each_elements_sizes` |
| the small file without the sizes or the unknown ones; a key the policy does not know | `test_the_captures_small_file_holds_them_and_names_nothing_a_bundle_would_not` |
| a cut trace, a torn line or shared names still whole | `test_a_report_read_short_or_under_shared_names_is_not_whole` |
| any command's captures; a cached, failed, cut or unsized one as the full one | `test_a_history_that_does_not_say_leaves_the_pool_as_typed` |
| only back to the full one; only twenty; every one ever taken | `test_the_history_goes_back_to_the_last_full_capture_and_twenty_at_least` |
| each check of the small file, each error not caught | `test_a_damaged_capture_neither_stops_the_build_nor_widens_the_pool` |
| no declared budget; an unread memory; the listing with the sizes | `test_later_captures_only_add`, `test_unknown_free_memory_says_so`, `test_the_store_listing_carries_no_sizes` |
| a free memory of 0 read as missing; a budget of 0 read as one | `test_no_free_memory_leaves_one_job` |
| the ceiling or seed as without the flag, or above the typed one; the history read without the flag; page cache as used memory | `test_only_the_flag_reads_the_history`, `test_the_header_says_what_the_pool_gets` |
| shared names matched by rank; an unknown size not said; no end to the look back; a FIFO opened; a damaged outcome read | `test_a_name_several_elements_share_counts_in_each_capture`, `test_a_later_full_capture_without_a_size_is_named`, `test_the_history_goes_back_to_the_last_full_capture_and_twenty_at_least`, `test_what_is_no_file_holds_nothing_up`, `test_a_damaged_context_is_no_baseline` |
| the flag without `--bst-patch` | `test_the_flag_is_for_the_patched_pool` |

**Deviation:** no gate change and no profile of its own for incremental builds (## Decision). **Limits:** a build that outgrows its
history has the default's memory limit under a lower ceiling, which 9 of 118 did not survive (the default: 42). Model figures only: no host here runs a wide patched build.
