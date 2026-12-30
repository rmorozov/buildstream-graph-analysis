# UX-4469: a build stopped by Ctrl-C is reported as one whose elements failed

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-4460`'s build of 383 freedesktop-sdk elements, stopped at its time, 2026-12-30 | **Serves:** R1, R2 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Lows:** `report` · message

**Guard:** `tests/unit/test_a_stopped_build_is_not_a_failed_one.py`

**Raises:** `bga/analyzer.py`, `bga/findings.py`, `bga/ingest/models.py`, `bga/disclosure.py`, `bga/plural.py`, `bga/report/text.py`, `bga/validation/invariants.py`, `tools/bst_extract_run.py`, `tools/bst_log_to_chrome_trace.py`, `tools/chrome_trace_to_bga_trace.py` - one published key and its sentence

## Motivation

```text
$ bga analyze, above-libxml2 of round 360, stopped by one SIGINT after 4 h 55 min
THIS BUILD FAILED: 4 elements ended in FAILURE (components/spirv-llvm-translator.bst, components/udisks.bst, components/wget2.bst, ...)
    -> Capture a build that runs to completion: no figure here describes a finished build.
14.9 min of the critical path went to 4 failed task attempts that produced nothing
    -> Find why the attempts failed: their time is on the chain and produced nothing.
```

Nothing is wrong with the four. BuildStream's own log says `buildbox-run failed with returncode 130` for each and `WARNING Build Terminated`.

## Decomposition

surfaces: the run's outcome in `tools/bst_extract_run.py`, the failure findings in `bga/findings.py`
inputs: a Ctrl-C; a real failure and then a Ctrl-C; `--on-error terminate`
track: judgement: what tells a cut element from one that failed just before

## Decision

```text
Route:     BuildStream writes `main:<element>] STATUS  Build terminating` for each job that it stops, then the job's own FAILURE. A sandbox that
           it stopped ends by a signal: `buildbox-run failed with returncode 130`. Both together say cut. One alone does not: an element's own command may
           fail in that second, and a sandbox killed with no stop asked for (137, out of memory) did fail
           the cut ones go to `build_outcome.cut_elements`, and `failed_elements` holds the others, so each reader of a failure needs no change
Rejected:  `WARNING Build Terminated` alone: with a real failure before the stop the line is `FAILURE Build`, for a Ctrl-C too
           a status of its own in the trace: `rebuild_cost` and others ask whether an attempt gave an artifact, and a cut one did not
Files:     tools/bst_log_to_chrome_trace.py tools/chrome_trace_to_bga_trace.py tools/bst_extract_run.py bga/ingest/models.py bga/analyzer.py
           bga/validation/invariants.py bga/findings.py bga/report/text.py bga/plural.py bga/cli.py bga/disclosure.py
Size:      about 80 lines, 120 of tests
Guard:     the new file, on lines of three real builds
Mutation:  the return code not read; the stop line not read; the stop kept over a new try; `Terminated` not read; the cut one's time counted as failed; not said
Class:     product
Invariant: an element is in one of the two lists; a build with a cut element is never read as finished
```

## Required Fix

A stopped build is called stopped, and no reader is sent to look for why the cut elements failed.

## Out of Scope

The figures of a partial build. Declined: they already say that they are partial, because the headline does.

## Acceptance Test

A log with `Build Terminated` and return code 130 reads as stopped; one real failure before it is still named. Mutation: the return code not read.

## Outcome (round 366, 2026-12-30) — 🟢 Done

**Premise:** held. Real builds of BuildStream 2.8.2, by `docs/audits/data/round-366/stop_a_build.py`, and round 360's build of 383 elements stopped at its time:

```text
                                               before              after
int             one SIGINT                     failed long, long2  failed -     cut long, long2   interrupted
fail-int        a real failure, then SIGINT    failed all three    failed bad   cut long, long2   interrupted
fail-terminate  `--on-error terminate`         failed all three    failed bad   cut long, long2   not interrupted
round 360's above-libxml2                      4 failed            0 failed, 4 cut                interrupted
```

A build after a stop in the same log answers for itself: the first version carried the stop into it.

### Mutations verified red and reverted (15)

| # | mutation | reddened |
|---|---|---|
| A1 | the return code not read; the stop line not read | 2, 3 |
| A2 | the stop kept over a new try, over a new command; `Terminated` kept over it | 1, 1, 3 |
| A3 | `Terminated` not read; a cut with no last line not taken for a stop | 1, 2 |
| A4 | a cut element counted as failed; its time counted as failed; cut, then built, still cut; cut, then only fetched, not cut | 6, 1, 1, 1 |
| A5 | the cut ones not said by the report, by the extraction, by the gate | 1 each |
| A6 | an element with no task called cached after a stop | 1 |

### Deviation from the Required Fix

None. A sandbox killed for memory in the same second as a stop reads as cut: the log says the same of both.
