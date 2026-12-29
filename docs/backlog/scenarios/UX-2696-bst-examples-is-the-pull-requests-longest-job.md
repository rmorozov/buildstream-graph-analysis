# UX-2696: bst-examples is the pull request's longest job

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** Ruslan's thread "Speed up our quality gate", 2026-12-22 | **Serves:** every lane's push-to-green cycle | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `process` · ours

**Guard:** `tests/unit/test_every_example_step_runs_on_one_runner.py`

**Raises:** `tools/dev_bst_examples_spread.py`: a run now has two spans, and the longer one is read.

## Motivation

After `UX-2690` and `UX-2693`, `bst-examples` is the critical path. Of its 15.4 min median, `11-serial-giant` takes 260 s,
`16-memory-bound-giant` 133 s and `06-macro-micro-optimization` 79 s; the other 22 steps take the rest in series.

## Decomposition

surfaces: `.github/workflows/ci.yml` (`bst-examples`), the guards that read its steps
inputs: the steps that read an earlier step's capture; the one artifact it uploads
gap: independent examples run in series
track: judgement

## Required Fix

Two or three runners take independent groups of examples. A step that reads another's capture stays beside it.

## Out of Scope

Which examples run.

## Acceptance Test

Every step runs in exactly one group; the job's wall is pasted before and after.
