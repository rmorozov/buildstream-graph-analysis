# UX-1680: analyze attaches the Plane 2 report beside a published capture instead of only naming it

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 192's architect, shaping UX-1572/UX-1574 (2026-12-04) | **Serves:** R1, R2 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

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
           every element the report traced has a BUILD task in the run; every element the run built for over 5 s has a time in the report; and each
           element's `element_span_s` fits its task: at most 1 s longer, and at most 10 s shorter, or 1% to a cap of 20 s
           A name without its junction is the one element that it can be, or the report is refused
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

## Outcome (round 336, 2026-12-26) — 🟢 Done

**The gap**, `bga analyze run` on the newest published capture (`a5eb956a-incremental_jsauto-b4j4-51992599427`): 213 lines, no detailed figure, and a sentence that
names the file it did not read. **The close**: 254 lines, equal to `bga analyze run --plane2 native-report.json` but for the path in one suggested command. The row's own capture (`5ec57a69`) prints
`host-saturated` and the job sizes now, without the flag. `bga view` uses the report as well, through the same function.

**Whose report it is**, over the 40 published freedesktop-sdk captures, each run against every report:

```text
the run's own report      15 used; 11 from before the element times and 7 over the 64 MB that the viewer reads are named with that reason;
                          7 hold no time of an element that the run built for minutes, so they are incomplete, and say so
another run's report      1,560 of 1,560 refused
```

Over the 22 captures with element times (541 elements), an element's processes ran at most 0.51 s longer than its task, and 7.6 s or 0.9% shorter.

Run again on `42e254a79` for this record, one mutation of them all:

```text
$ mkdir /tmp/fx && sh docs/audits/data/round-336/fetch_captures.sh /tmp/fx      (every `captures/fdsdk/*` branch: 40)
$ python3 docs/audits/data/round-336/whose_report.py /tmp/fx
40 captures; own report {'used': 15, 'not used': 25}; another run's report {'refused': 1560}
$ R=/tmp/fx/5ec57a69-incremental-b4j4-47211049173
$ bga analyze $R/run | wc -l; bga analyze $R/run --plane2 $R/native-report.json | wc -l; bga analyze $R/run --no-plane2 | wc -l
200
200
187
$ python -m pytest -q -n0 tests/unit/test_analyze_finds_the_report_beside_a_capture.py
30 passed in 3.26s
```

One mutation, no identity at all: `return None` as the first line of `_another_run` in `bga/plane2.py`.

```text
$ python -m pytest -q -n0 tests/unit/test_analyze_finds_the_report_beside_a_capture.py
FAILED ...::test_another_runs_report_one_level_up_is_named_and_not_used[_another_build-it traced zlib.bst, which this run did not build]
19 failed, 11 passed in 3.23s
$ python3 docs/audits/data/round-336/whose_report.py /tmp/fx
40 captures; own report {'used': 33, 'not used': 7}; another run's report {'used': 1560}
```

### Mutations verified red and reverted (15)

Each reddens the file that `Guard:` names: the element test dropped, a missing element accepted, a longer element accepted, a shorter one accepted, no identity at all, the size bound dropped, the
fingerprint blind to the report that is not used, a stored page analysis from before the report was used kept, no cap on a long build, the page without the reason,
an element named and not timed accepted (Codex on PR 574),
a used report with no raw log called one whose log is there; a shared last name accepted, one
whose other owner is named refused, the builds of two junctions read as one (Codex, on the join).

### What a user sees that is new

- A finding can go as well as come: "86.2% of the replayed build is pulled in by one edge" is not said on that capture, since the detailed report saw that edge read.
- Two short builds of one commit whose times agree within 10 seconds are not told apart.
- `bga correlate RUN` still wants the report named.
