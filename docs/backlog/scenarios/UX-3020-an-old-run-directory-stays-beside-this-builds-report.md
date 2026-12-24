# UX-3020: an old run directory stays beside this build's report

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 272's breaker, 2026-12-23 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none yet - `tests/unit/test_a_capture_reports_its_own_build.py` holds the same claim for the other named outputs

## Motivation

`bga capture run --run-dir run` over an earlier run directory, and a build whose log has no `Targets:` line (or an interrupted one): the
extraction fails with one warning, and the earlier `run/elements.csv` stays beside this build's report. Main does the same. A `bga analyze run`
then reads the earlier build. `bga snapshot` makes a new directory each time and is not affected.

## Decomposition

surfaces: the run directory step of `bga capture run` in `tools/bst_native_build_tracer.py`, `extract_run` in `tools/bst_extract_run.py`
inputs: an old run directory; an extraction that fails at its start, one that fails half way, one that succeeds with fewer files
gap: `extract_run` writes over what is there and removes nothing

## Required Fix

After a capture, a run directory it names holds this build's files or none of the ones an extraction writes. A file the user put there stays.

## Out of Scope

`bga extract` on a directory the user names.

## Acceptance Test

A capture whose extraction fails, over an old run directory: no file an extraction writes is left in it, and another file is; a mutation
that keeps the old ones reddens it (container).
