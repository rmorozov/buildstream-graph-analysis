# UX-3452: the demo store holds the Plane 2 report

**Priority:** Low | **Status:** ⚪ Not Started | **Found by:** the documentation walk of 2026-12-24 | **Serves:** R1, R2 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_stranger_has_a_seed.py`

## Motivation

`README.md` calls `bga gen-synthetic --store` the way into the whole tool, and `bga correlate @last` refuses on what it
plants: the raw Plane 2 log is there and the report made from it is not.

## Decomposition

surfaces: the planted store; `gen-synthetic`'s closing message; `README.md`; `docs/guides/viewer.md`'s verbatim block
inputs: both runs of the default store
journey: a stranger with no BuildStream runs each command that reads a capture
gap: one file a real capture writes is not planted

## Required Fix

Plant `plane2.json` and `plane2-resource.json`, folded from the planted log by the capture's own reader.

## Out of Scope

The bare run directory (no `--store`), which stays Plane 1 only.

## Acceptance Test

Every command in `bga --help`'s "read one finished capture" group that takes a capture alone exits 0 on the store, and
the planted report is the one `bga capture report` makes. Mutation: the report not planted.

## Outcome

**Premise:** held. Before, on a planted store, `bga correlate @last` exited 2 with "has no Plane 2 report: the run was
captured without Plane 2". **After**, exit 0:

```text
$ bga gen-synthetic --store DIR && cd DIR && bga correlate @last
============================================================
Two-Plane Correlation (Plane 1 x Plane 2)
============================================================
```

`test_every_command_that_needs_only_a_capture_answers` runs each such command of `bga --help`'s group on the store, and
`test_the_report_is_the_one_capture_report_makes` compares the planted report with `bga capture report`'s. The raw log is now
written with no timestamp in its gzip header, so two stores from one seed are the same bytes.

### Mutations verified red and reverted (1)

| # | mutation | failed of 22 |
|---|---|---|
| S1 | the report not planted | 3 |

### Deviation from the Required Fix

None. Four fixtures that used the demo as a capture without a Plane 2 report now remove it first.
