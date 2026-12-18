# UX-1576: the memory answer counts the jobs inside an element and says why an envelope is missing

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** outsider walk round 4, LLVM in fdsdk + fdsdk re-walk, 2026-12-04 (Ruslan's thread) | **Serves:** R5, R3 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_memory_answer_counts_jobs_inside_an_element.py`

## Motivation

On `captures/fdsdk/5ec57a69-incremental-b4j4-47211049173` (L: target spirv-llvm-translator, cut llvm, EPYC 9V74 4/2 cores), `correlate` says llvm's largest process peaked at 2388 MB "(the capture recorded no host memory, so this cannot do it for you)" while `run-context.json` holds `host_memory_mb 15983`: the envelope is skipped because builders 4 exceeds the 2 measured elements. And the envelope sums one process per builder, while llvm ran up to 8 work processes (`peak_work_concurrency`): at `-j16` its `cc1plus` peaks need ~38 GB.

Write-up: project folder `outsider-walk-2026-12-04/outsider-walk-round4.md`.

## Decomposition

Surface: `bga/correlate.py` `_memory_envelope` and the peak-memory row. Input classes: builders > measured elements; one dominant element; no host memory.

## Required Fix

The missing-envelope reason is stated truthfully; for an element over half the wall, print max-jobs (or peak work concurrency) × its per-process peak against host memory, beside UX-1572's projection.

## Out of Scope

Summing measured RSS over time.

## Acceptance Test

On L the row names fewer measured elements than builders, and the in-element line reads 9.3 GiB at -j4 of 15.6 GiB; a mutation restoring the old message reddens it.

## Decision

```text
Route:     (a) correlate's peak-memory row gets the envelope dict, not a bool: no host memory keeps today's sentence;
           `at_observed_builders` None with fewer measured elements than builders says so; (b) for the element UX-1572
           projects, jobs (resolved, else requested) x its peak RSS against host memory at the current -j and each
           projected N, labelled an upper bound
Rejected:  `peak_work_concurrency` (8, counts `as` and drivers); clamping the envelope to the measured count
Files:     bga/correlate.py (`_recommend` ~1247-1265 and caller); bga/element_scaling.py; bga/findings.py (UX-1572's
           finding); tests/unit/test_the_memory_answer_counts_jobs_inside_an_element.py
Guard:     that file - builders 4, 2 measured, host memory set: names fewer measured elements, never "recorded no host
           memory"; the in-element line reads 9.3 GiB of 15.6 GiB at -j4
Mutation:  the old else branch restored - reds
Class:     product
Invariant: none
Split:     track C after UX-1572
Question:  none; the Acceptance Test's "~9.6 GB" reads the formatter's GiB (9.3)
```

## Outcome

Track C, after UX-1572. L's capture records host memory (`host_memory_mb 15983`), 2 measured elements, 4 builders.

**Gap measured** (L, the code before this commit):

```text
$ python3 -m bga.cli correlate <L>/run <L>/native-report.json | grep "largest single"
    - its largest single process peaked at 2388 MB resident — multiply by however many elements build concurrently
      before raising `builders` (the capture recorded no host memory, so this cannot do it for you)
```

**Close measured** (same command, then `analyze --plane2`):

```text
    - its largest single process peaked at 2388 MiB resident — no envelope at `builders` 4: peaks were measured for 2
      elements, fewer than the 4 builders, so nothing sums to 4 elements
    - if each of 4 jobs held one process at its largest peak (2388 MiB): 9.3 GiB of 15.6 GiB host memory at -j4; -j8
      18.7 GiB, -j16 37.3 GiB, -j32 74.6 GiB — not a bound: a job can run several processes at once
$ python3 -m bga.cli analyze <L>/run --plane2 <L>/native-report.json | grep "if each"
    components/llvm.bst: if each of 4 jobs held one process at its largest peak (2388 MiB): 9.3 GiB of 15.6 GiB ...
```

The row now takes the envelope dict: `{}` (no host memory, or no peaks) keeps today's sentence; `at_observed_builders`
None names the measured count against the builders (or the missing builders count); the in-element line is the second
step `memory-in-element` and a detail line of UX-1572's `host-saturated` finding. Jobs are `resolved_jobs`, else
`requested_jobs` (4 on L; `peak_work_concurrency` 8 counts `as` and drivers, rejected). Host memory is the capture's
`memory_budget_mb` else `host_memory_mb`, as the envelope reads it. The Acceptance Test's "~9.6 GB" is this formatter's
9.3 GiB (2,445,660 KiB x 4). The line is not called an upper bound: llvm ran 7.7 work processes on average at -j4
(`mean_work_concurrency`), so one process per job under-counts it. The row's peak is MiB (it read MB, 1024^2 bytes),
beside the line's MiB peak and GiB totals.

**Mutation table** (guard file, 8 tests; each applied, run, restored from the original text; 8 passed after):

| mutation | reddened | count |
|---|---|---|
| the old no-host-memory sentence restored for every row | fewer measured elements; no builders count | 2 failed, 6 passed |
| `at_observed_builders` None falls to the old sentence | the same two | 2 failed, 6 passed |
| requested jobs before resolved | `-j2` from a resolved width of 2 | 1 failed, 7 passed |
| jobs ignored in the bytes (`n * peak` -> `peak`) | 9.3 GiB of 15.6; resolved; the finding line | 3 failed, 5 passed |
| the "recorded no host memory" suffix dropped from the in-element line | no host memory said | 1 failed, 7 passed |
| "not a bound" -> "an upper bound: every job peaking at once" | the claim | 1 failed, 7 passed |
| the row's `MiB` -> `MB` | the row's unit | 4 failed, 4 passed |
| the finding's memory detail line dropped | the finding carries the line | 1 failed, 7 passed |

**Codex review** (#366 at ac4f0386, P2): `element_scaling.project` returned before `memory` for a not-host-bound
element and returned None for an unknown serial stretch, so neither printed the -j line. Now `memory` is computed
whatever the projection, with projected jobs only beside a projection; an unknown serial stretch carries no scaling line.

```text
L's row, 2.4 of 4 cores busy (or the serial stretch unknown), 4 jobs, 2388 MiB peak, 15.6 GiB host
ac4f0386:  KeyError 'memory' (not host-bound); project() is None (serial unknown) - no memory-in-element step
this fix:  "if each of 4 jobs held one process at its largest peak (2388 MiB): 9.3 GiB of 15.6 GiB host memory at
           -j4 — not a bound: ...", no -j8, no host-saturated step
```

`bga correlate` on L and D: byte-identical to ac4f0386 (L's llvm is host-bound with a known stretch; D has no element
over half the wall). Goldens unmoved (`dev_refresh_analysis.py`: 0 of 2 disagree).

| mutation | reddened | count |
|---|---|---|
| `memory` gated on `projections` again | not-host-bound; serial-unknown | 2 failed, 28 passed |
| an unknown serial stretch returns None again | serial-unknown; the no-samples test | 2 failed, 28 passed |
| not-host-bound returns before `memory` | not-host-bound | 1 failed, 29 passed |
