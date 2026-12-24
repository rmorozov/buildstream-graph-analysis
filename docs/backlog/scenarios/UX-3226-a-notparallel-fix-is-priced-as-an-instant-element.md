# UX-3226: a `notparallel` fix is priced as if the element became instant

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** the agent-skills outsider walk, 2026-12-24, main afdd942fc, examples/06 (/mnt/project-files/agent-skills-walk-2026-12-24/) | **Serves:** R1, R2 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_notparallel_saving_is_an_upper_bound.py

## Motivation

`correlate` says core `asked for -j1: remove notparallel` and that fixing it `saves 7.0 s (23.0% of the build)`. The
7.0 s is the element becoming instant; no estimate is given at the host's width. Measured after the fix, core went from
10 s to 4 s (stall, step 9).

## Decomposition

surfaces: the element saving in `bga/whatif` and the correlate line for a `-j1` element
inputs: a `-j1` element on 4 cores, on 1 core; an element already wide
journey: R1 decides whether the parallelism fix is worth it
gap: the price is an upper bound labelled as a saving

## Required Fix

For an element whose native build asked for -j1, the saving is projected at the host's cores from its measured CPU (or labelled as the upper bound).

## Decision

Files: bga/correlate.py, tests/unit/test_a_notparallel_saving_is_an_upper_bound.py
Guard: `tests/unit/test_a_notparallel_saving_is_an_upper_bound.py`
Mutation: drop the sentence; divide by the resolved jobs
Model: sonnet, high

- **Cause:** confirmed. `_low_cores_step` (`bga/correlate.py:1260`) joins `impact_text`'s instant saving to "remove `notparallel`" with no caveat.
- **Route:** label it. Append to the `pinned-to-one-job` step only:
  - `. That worth is an upper bound, core.bst taking no time: its 9.6 s of measured CPU over the host's 4 cores is 2.4 s at best, against 10.0 s now`
  - With no CPU or host core count, stop after `taking no time`.
  - Use `run_context.host_cpu_count`, not `resolved_jobs`, which is 1 for core on the walk. The current length comes from Plane 1's build duration.
- **Rejected:** a projected saving. It returns the same 7.0 s (12.05 s on the fixture), and a serial-fraction model is out of scope.
- **Files:** `bga/correlate.py` (`_low_cores_step`; `_recommend`/`_starved_steps` pass the core count), `docs/guides/cli.md` if it quotes the line. Size ~20. No schema change; `recommendations[].text` changes.
- **Guard:** `tests/unit/test_a_notparallel_saving_is_an_upper_bound.py`. Core's line holds "upper bound" and CPU/cores recomputed from the fixture (4.1 s). Also check the page's `_card_note`.
- **Mutations:** drop the sentence; divide by `resolved_jobs`.
- **Inputs:** 4 cores; 1 core (sentence still true); no core count; an element already wide (no sentence).
- **Correct in the row:** Acceptance Test -> "the text says the saving is an upper bound and gives the CPU-over-cores floor".

## Out of Scope

A model of the element's own serial fraction.

## Acceptance Test

On the macro_micro fixture, core's line says its saving is an upper bound and gives the CPU-over-cores floor; dropping the sentence reddens it.

## Outcome

Gap, base 185e2ed3d, `correlate` on macro_micro, core's line ends at `raise its job count before touching its sources`,
after `fixing it is worth 12.1 s (26.1% of the build)`.

Close, the same command, the line's end:

```text
... before touching its sources. That worth is an upper bound, core.bst taking no time: core.bst would still take at least 4.1 s (16.4 s of measured CPU over the host's 4 cores), against 19.1 s now
```

| input | the line ends |
|---|---|
| 4 cores | the sentence above |
| 1 core | `at least 16.4 s (16.4 s of measured CPU over the host's 1 core), against 19.1 s now` |
| no core count, no CPU, or more CPU than wall times cores | `core.bst taking no time` |
| any other step, an element already wide | no sentence |

| mutation | reddened | run |
|---|---|---|
| sentence dropped | every case | 6 failed |
| CPU divided by the resolved jobs | the four-core line | 1 failed, 5 passed |
| the implausible-CPU check removed | that case | 1 failed, 5 passed |
| walls built from raw task spans too | the raw-span case | 1 failed, 6 passed |

Not covered: where two or more elements share the finding, the grouped line says `waiting, not computing` and
prints neither the `notparallel` remedy nor the bound, as before this row.
