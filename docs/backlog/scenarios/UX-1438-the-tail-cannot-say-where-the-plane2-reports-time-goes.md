# UX-1438: the tail cannot say where the Plane 2 report's time goes

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** [the tail audit](../../audits/perf-snapshot-tail-2026-11-29.md) (2026-11-29) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** test_the_tail_names_the_reports_parts.py

## Motivation

`tail.json` holds one `Plane 2 report` row, the tail's longest. The owner
reads it from his field runs, and it cannot say whether the records, the
correlation, the fold or the opens wait took the time. UX-1436, UX-1437
and UX-1439 each move one of them, and the largest shard's share is the
reading UX-1439's sandbox routing needs.

## Decomposition

Input classes: a log parsed in one shard, in several, a snapshot with and without `--jobserver`. Journey: `bga snapshot`'s `tail.json`.

## Decision

```text
Route:     progress.part(name) records a sub-row into the enclosing timed() row's `parts` list, so tail_us and every total sum top-level rows only
Files:     bga/progress.py; bga/schemas.py; bga/disclosure.py; tools/bst_native_build_tracer.py; docs/audits/perf-snapshot-tail-2026-11-29.md; tests/unit/test_the_tail_names_the_reports_parts.py
Guard:     test_the_tail_names_the_reports_parts.py
Mutation:  part() appending a top-level row reddens the tail_us clause; dropping the `fold` part reddens the names clause
```

## Required Fix

`progress.part(name)` records a sub-row into the enclosing `timed()` row's
`parts` list, as `_CURRENT_CALLS` buffers calls, so `tail_us` and every
total still sum top-level rows only. A part row is `{name, wall_us,
workers?, shard_records_max_share?}`, with no VmHWM reset. The tracer wraps
`records`, `correlation`, `fold`, `opens wait`, `declared-vs-used` and, with
`--jobserver`, `jobserver readers`. `tail/v1` stays at v1: the field is
additive. `parts[]` is on the `tail_part` vocabulary and the policy.

Rejected: nested `timed()` rows, each a top-level row that double-counts
the tail; a separate parts file, two ledgers that drift (UX-1078).

## Out of Scope

Worker-side CPU accounting, and parts on any other phase.

## Acceptance Test

A `bga snapshot` on the audit's 248,545-process log writes a `Plane 2
report` row with all six part names, or five without `--jobserver`, covering
at least 90% of the row's wall. `bga snapshot --list` totals are unchanged
against `46463db6`.

## Outcome (round 178, 2026-11-30)

**Gap measured.** Before: the `Plane 2 report` row had `name`, `wall_us`,
`peak_rss_bytes`, `calls`, `stage` and nothing inside its wall.

**Close measured.** `load_and_summarize` inside `progress.timed`, on a
generated log (300 sandboxes x 300 processes, 3 shards):

```text
{"name": "Plane 2 report", "wall_us": 3860489, "parts": [
 {"name": "records", "wall_us": 1625417, "workers": 3, "shard_records_max_share": 0.3495},
 {"name": "correlation", "wall_us": 1}, {"name": "fold", "wall_us": 2221031},
 {"name": "opens wait", "wall_us": 7876}, {"name": "declared-vs-used", "wall_us": 1}]}
parts / wall = 0.9984
```

`tail_us` sums the one phase. The 248,545-process log is not in this
container: its 90% and the `--list` comparison are unmeasured here.

| mutation | reddened |
|---|---|
| `part()` also appends a top-level row | the `tail_us` clause and the parts clause, 3 failed |
| the `fold` part dropped | the names clause, 1 failed |
| the largest shard's share not noted | the records clause, 1 failed |
| the part-name policy `B:tail_part` -> `C` | the off-list-name clause, 1 failed |
| every launch refused, `workers` left at N | the refused-launch clause, 1 failed |
| the `jobserver readers` part moved out of `timed("Plane 2 report")` | the placement clause, 1 failed |

**Deviation.** The 248,545-process Acceptance log was absent in this container, so
coverage was measured on a 300x300 generated log: 0.998 of
`load_and_summarize`. `main`'s row also holds `read_element_projects`,
`report_block` and `json.dump`, which are not parts. A refused launch of
every shard reports `workers` 1: one in-process pass is what ran.

**Round 178 hold (2026-11-30).** Not closed, no status move. The Acceptance asks for six part names at 248,545 processes (five without `--jobserver`), at least 90% coverage, and `bga snapshot --list` totals unchanged against `46463db6`. The combined reading of `670810d6` does not measure those clauses, and the 300x300 reading above is not that log. The row stays 🟡 In Progress until they are run.
Partial reading, `step.py` at 248,545 on `670810d6`: five part names (six with `JOBSERVER=1`), and the parts sum to 9.8 of 10.6 s of the step's wall (10.2 of 11.2 s with `JOBSERVER=1`). The real row's extra work (`read_element_projects`, `report_block`, `json.dump`) and `--list` are still unmeasured.

## Review of #358 (2026-12-01)

**`records.workers` after a partial refusal.** Four shards, only shard 0
started: the report matched serial, but the row said `records.workers = 4`
beside `fold.workers = 1`; only the all-refused branch corrected it.
`parse_records` now counts the phase-A workers whose pickle arrived and notes
`max(1, ran)`, `fold`'s convention.
`test_a_partly_refused_start_counts_the_workers_that_parsed`: shards 2 and 3
refused, shard 1 started and lost in phase A; both rows say 1.

| mutation | reddened |
|---|---|
| the mixed branch notes no `workers` (as at `b6ed2a27`) | the partial clause, `assert 4 == 1` |
| `ran` counts started jobs, not parsed ones | the partial clause, `assert 2 == 1` |

## Close (round 326, 2026-12-26)

A real `bga snapshot` over the audit's 248,545-process log (rebuilt with `genlog2.py`; a stub `bst` that hands over the log, and a stub `bwrap`), four cores:

```text
run                                 parts   named share of the row
without --jobserver, twice          five    95.6%, 95.2%
--jobserver auto, e9256cf33         six     64.9%  (row 25.13 s)
--jobserver auto, this round        seven   96.7%  (row 22.27 s, pool escapes 5.82 s)
```

**Gap found by the reading.** With `--jobserver`, `report_escapes` reads the whole raw log a second time inside the row, outside any part. It has its own part now,
`pool escapes`, in the `tail_part` vocabulary; the extra pass itself is `UX-3781`. So the Acceptance's six names are seven.
`bga snapshot --list` over one store from `46463db6` and from main: the same bytes, tail and build figures (121,053,477 bytes).

| mutation | reddened |
|---|---|
| the escape read left outside its part | the placement clause and `test_the_escape_read_runs_under_its_part`, 2 failed |
