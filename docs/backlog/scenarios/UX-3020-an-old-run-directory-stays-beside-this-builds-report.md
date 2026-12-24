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

## Decision

`Route:` `bst_extract_run` names the files it writes in one tuple, `RUN_FILES`, beside the code that writes them. A capture with `--run-dir` drops
those from the directory where it drops the earlier report and trace: once its build has begun, so a refused or never-started capture takes nothing.
An extraction that raises, or is interrupted, drops them again, since it may have written the first. Nothing else in the directory is touched, and
a path there that is a directory or a device is left. "Is the run directory complete" is asked of the files, not of the directory.
`Rejected:` extract into a new directory and swap: the user's own files would move.
`Files:` `tools/bst_native_build_tracer.py`, `tools/bst_extract_run.py`
`Guard:` `tests/unit/test_an_old_run_directory_is_not_this_builds.py`
`Mutation:` keep the old ones; drop them before the build begins; keep a half-written extraction; drop every file
`Class:` product
`Invariant:` after a capture whose build began, `--run-dir` holds this build's extraction or none; a file no extraction writes stays; a capture that
began no build changes nothing there
`Proof:` a capture through `main` with a fake `bst`, over an old run directory: extraction refused, cut half way, complete

## Attacks

- Medium: `BGA_BASELINE_RUN_DIR` naming the same directory loses its baseline when the build begins. Accepted: the capture was told to replace it, and
  says that it has no baseline.
- Medium: a SIGKILL half way leaves half an extraction. Accepted: each file there is this build's, and `run-context.json` is not there or is.
- Low: `elements.csv`, in the Motivation, is no file an extraction writes today. The guard uses the four that are.

## Required Fix

After a capture, a run directory it names holds this build's files or none of the ones an extraction writes. A file the user put there stays.

## Out of Scope

`bga extract` on a directory the user names.

## Acceptance Test

A capture whose extraction fails, over an old run directory: no file an extraction writes is left in it, and another file is; a mutation
that keeps the old ones reddens it (container).
