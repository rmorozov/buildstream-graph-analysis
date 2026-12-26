# UX-1680: analyze attaches the Plane 2 report beside a published capture instead of only naming it

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 192's architect, shaping UX-1572/UX-1574 (2026-12-04) | **Serves:** R1, R2 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_analyze_finds_the_report_beside_a_capture.py

## Motivation

On `captures/fdsdk/5ec57a69-incremental-b4j4-47211049173`, `bga analyze run` prints "Plane 2 not attached to this run: a report exists at …/native-report.json" (UX-1365) and every Plane 2 Key Finding (UX-1572's projection, UX-1574's read edges, the builders contention line) is absent until the reader re-runs with `--plane2`. The in-job `analyze.txt` of every published capture has the same hole.

## Decomposition

Surfaces: `bga/cli.py` (~2195, `args.native_report = sibling_plane2(...)`), `bga/run_store.nearby_native_report`, `bga/plane2.absence`. Input classes: store run with `plane2.json`; published capture with `native-report.json` beside `run/`; a report one level up that belongs to another run.

## Required Fix

`analyze` attaches `nearby_native_report` when no `--plane2` is given and the report's run identity matches the run; a mismatch keeps UX-1365's pointer and says why.

## Out of Scope

`bga view`'s store layout.

## Acceptance Test

`bga analyze L/run` on the capture above prints the Plane 2 sections without `--plane2`; a report from another run one level up is not attached; a mutation dropping the identity check reddens it.

## Decision

```text
Route:     `plane2.attachable`, the one place `analyze`, `view`, `sweep` and the fingerprint ask, also returns the published `native-report.json`
           when it is this run's. What it prints is then what `--plane2` with that file prints
Identity:  neither file names the other, and two captures of one commit have equal cache keys (four `a5eb956a` captures: one sha256). So three facts:
           every element the report traced has a BUILD task in the run; every element the run built for over 5 s is in the report; and each
           element's `element_span_s` fits its task: at most 1 s longer, and at most 10 s shorter, or 1% to a cap of 20 s
Refused:   the sentence of today, then why: another build's elements, an element it lacks, an element's other time, or nothing to compare (a report from before 0.6). A false refusal costs what today costs
Limit:     two short builds of one commit whose times agree within the bound are not told apart
Rejected:  the time test alone: the breaker found 2 of 1,560 foreign reports taken, each with few elements in common
           the whole report's length against the run's: tried first, refused 4 of 40 captures' own report and took 28 of 1,532 foreign ones
           the cache key set alone: equal between runs of one commit
           a stamp in new reports: helps no published capture, and the two facts already separate them
           by place alone (`run/` beside the report): a second run written into the same `run/` takes the first one's report
Files:     bga/plane2.py
           bga/fingerprint.py
           tools/bga_view.py
           docs/guides/cli.md
           tests/unit/test_analyze_finds_the_report_beside_a_capture.py
Size:      about 90 lines
Guard:     tests/unit/test_analyze_finds_the_report_beside_a_capture.py
Mutation:  drop each of the three tests; attach without any
Class:     product
Split:     none
Question:  none
```
