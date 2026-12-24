# UX-3416: `Next:` promises a check against the store's noise that does not run

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** the repeat outsider walk, 2026-12-24, main 5baf534a9, examples/06 renamed (/mnt/project-files/agent-skills-walk-2026-12-24-repeat/) | **Serves:** R1 | **Topic:** cli | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_compare_step_says_how_it_judges.py`

## Motivation

`snapshot` and `analyze` print `Whether it helped, judged against this store's noise` over `bga compare @prev @last`. That command reads no store:
with no `--baseline-run` it uses the fixed 1%. Two builds of one unchanged project then read as `IMPROVED (-1.6%)` and `REGRESSED (+4.5%)`
(`out/08`, `out/09`). `compute_band`'s own docstring measured a 1.8% standard deviation on this example.

## Decomposition

surfaces: `_compare_step` in `bga/findings.py`; the verdict text of `bga/compare.py`
inputs: a store with 2, 3 and 6 runs that pair; a declared build class and none; every timed element with the same key
journey: R1 follows `Next:` after a second build
gap: the sentence names a method the command does not use

## Required Fix

The step says what its command does, and a verdict over two runs of unchanged elements says that the project did not change.

## Decision

Files: bga/findings.py, bga/compare.py, bga/shift.py, docs/guides/cli.md, tests/unit/test_the_compare_step_says_how_it_judges.py
Guard: `tests/unit/test_the_compare_step_says_how_it_judges.py`
Mutation: the old sentence; the unchanged-project line dropped
Model: sonnet, high

- **Route:** where the store holds enough earlier runs for `--band-from-class` to accept, the step passes it and keeps the promise. Otherwise it says that two runs are judged on a fixed 1%, and that three or more runs of one build measure the noise.
- Where every timed element kept its key and the settings match (`nothing-rekeyed`), an improved or regressed verdict carries `_shift.undecided`'s sentence on the line under it, whatever the shift was.
- The kind and the exit code stay: comparing one project under two unrecorded settings is a real use.

## Out of Scope

Changing the 1%. Reading a band from the store without being asked.

## Acceptance Test

With two runs the step names the fixed 1%; with enough it runs the band and the printed command exits without a refusal; two builds of one project print the unchanged-project line.
