# UX-3020: an old run directory stays beside this build's report

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 272's breaker, 2026-12-23 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_an_old_run_directory_is_not_this_builds.py`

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

## Outcome (round 299, 2026-12-24) — 🟢 Done

**Premise:** held.

### The gap, measured

```text
a second build into the same --run-dir, its extraction refused     the last build's graph.json stays, and is read as this one's
the guard on 5c050cb6e                                               fails at import: no `RUN_FILES` to ask by
```

### After

```text
the guard here                                                      24 passed
a run file that is a link to the user's own                            the link goes, what it leads to stays (Codex, on `4458388d4`)
the four run files                                                  removed when the build starts; whole after it or none
a script that runs no build                                         the last run's files stay
an interrupt after the build                                        calls the directory complete only when all four are there
```

### Mutations verified red and reverted (15)

| # | mutation | failed |
|---|---|---|
| M1 | not cleared before the build | 1 |
| M2 | a partial extraction kept | 1 |
| M3 | the books without the run files | 4 |
| M4 | one file short is whole | 3 |
| M5 | the notice asks for the directory alone | 5 |
| M6 | the error loses the cause | 2 |
| M7 | cleared after the build | 1 |
| M8 | another file removed | 2 |
| M9 | a script's cleared before its build starts | 1 |
| M10 | a script's never cleared | 1 |
| M11 | a script's cleared with no build started | 1 |
| M12 | an empty file is a whole one | 1 |
| M13 | a direct build follows the link | 2 |
| M14 | a script's build follows it | 2 |
| M15 | the link left | 4 |

### Deviation from the Required Fix

A script's files are cleared at its teardown, once a build had started: before that nothing says it will build. `test_interrupt_lifecycle.py` called an empty directory complete; it now writes the four files.
