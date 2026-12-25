# UX-2630: a write-heavy element is told it waits, when its `buildbox-fuse` is computing for it

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-2440 | **Found by:** UX-2440's design readings, 2026-12-22 | **Serves:** R1, R4, R5 | **Topic:** analysis | **Area:** bga | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_a_write_heavy_element_is_not_called_waiting.py`

## Motivation

`bga/correlate.py`'s join verdict says "runs at only 0.47 cores busy — it is waiting, not computing" below
`_COMPUTE_BOUND_CORES`, and the builders advice prices an element at `cores_busy / builders`. Both read traced CPU
alone. On UX-2440's R1 storms the element holds 0.47-0.48 cores and its `buildbox-fuse` another 0.45 for the same
wall: the slot really draws about 0.93 cores, and the cause is its writes, not a wait.

## Decomposition

surfaces: `bga/correlate.py` (the join verdict, `_capacity` and the builders advice), its finding text
inputs: a write storm, a compute-bound element, an element that truly waits, a report with no daemon reading
gap: a low `cores_busy` has a cause the capture now measures and the advice does not read

## Required Fix

Decide in `bga/correlate.py` how the verdict and the builders advice read `fuse_cpu_us`: name file-view work as the
cause where it is large, and price a slot with it. With no daemon reading, today's text stands.

## Out of Scope

Changing `cores_busy` or `cpu_us`, which stay the element's own processes.

## Acceptance Test

In the container: a storm element's row names its file-view CPU instead of a wait; an element that sleeps still
waits; a report with no daemon reading is unchanged.

## Decision

- **When it is the cause:** `buildbox-fuse` kept at least half of what the element leaves of one core busy, and at least 0.25 cores. Below either, today's text stands.
- **Order:** a measured wait for a core comes first (the host is full), then the file view, then `-j1` and the unreached `-jN`. An element that also asked for `-j1` keeps that as a second sentence.
- **Price of a slot:** `(cores_busy + fuse cores) / builders`, over the whole run. `cores_busy` and `saturated` in the document stay the traced CPU.
- **Two ids, not reworded old ones:** `file-view-work` in `correlate`, `jobs-on-files` in `analyze`, so a consumer that filters on "waiting" stops matching these.

## Outcome

Round 312, 2026-12-25. An element with `UX-2440`'s R1 figures (1.78 s of its own CPU and 1.70 s of its fuse's over 3.77 s), `main` at `698d477bb` and here:

```text
main  runs at only 0.47 cores busy — it is waiting, not computing, despite asking for -j4
      0.47 of 4 cores busy at builders=1, i.e. 0.47 cores per concurrent element
here  runs at only 0.47 cores busy — buildbox-fuse, which serves its sandbox's files, kept 0.45 more busy, so it is not
      idle: look for many small writes or files before looking at what it computes.
      0.92 of 4 cores busy at builders=1, i.e. 0.92 cores per concurrent element, 0.45 of them buildbox-fuse serving files
no daemon reading: both lines are main's, byte for byte
```

| mutation | reddened |
|---|---|
| no file-view step | 7 cells, `test_a_storm_names_its_file_view` first |
| no 0.25 floor; the floor alone | `test_it_is_the_cause_only_where_it_is_large` |
| a slot without its fuse, in the ceiling; in the verdict line | `test_a_builder_slot_is_priced_with_its_file_view` |
| `analyze` still says waiting | `test_it_is_the_cause_only_where_it_is_large` |
| no grouped line | `test_a_group_names_each_elements_two_figures` |

A cut at 1.25 cores in `file_view_cores` survived its mutation: both callers ask only about elements under that line. It is removed.

Codex, on PR 542: the ceiling's reason put the whole run's fuse cores beside one element's figure ("1.75 cores per concurrent element, 1.50 of them"). Both are per
element now (0.75); the guard had held the mixed line and reddens on it.

**Not measured:** a fresh capture. This container has no BuildStream, so the storm is `UX-2440`'s recorded figures.

The verifier held this row: where the slot drew more than the host has, the ceiling was 0, was dropped, and 1 builder became 8. It is 1 at least now. A fuse
reading that is no number is no reading. The order against the sampler's own reading of a full host had no test. Five mutations, each red:
the 0 dropped, the 0 kept, a reading of any type, the file view before the sampled wait in `correlate` and in `analyze`.

**Deviation from the Required Fix:** the sweep's caveat and the `saturated` flag still read the traced CPU alone.
