# UX-4469: a build stopped by Ctrl-C is reported as one whose elements failed

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-4460`'s build of 383 freedesktop-sdk elements, stopped at its time, 2026-12-30 | **Serves:** R1, R2 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Lows:** `report` · message

**Guard:** none — open, no guard named yet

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

## Required Fix

A stopped build is called stopped, and no reader is sent to look for why the cut elements failed.

## Out of Scope

The figures of a partial build. Declined: they already say that they are partial, because the headline does.

## Acceptance Test

A log with `Build Terminated` and return code 130 reads as stopped; one real failure before it is still named. Mutation: the return code not read.
