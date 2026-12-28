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
those from the directory at its teardown, where its build had begun, so a refused or never-started capture takes nothing. The extraction writes into
a new directory in it (beside it, where there is none yet: `bga` takes a snapshot with a `run/` for a finished one), and its files are renamed into place at the end; one that raises, or is interrupted, leaves none. A link goes itself. Nothing else in the directory is touched, and
a path there that is a directory or a device is left. "Is the run directory complete" is asked of the files, not of the directory.
`Rejected:` swap the whole directory for a new one: the user's own files would move. Write in place, as first built: it went through the user's links.
`Files:` `tools/bst_native_build_tracer.py`, `tools/bst_extract_run.py`
`Guard:` `tests/unit/test_an_old_run_directory_is_not_this_builds.py`
`Mutation:` keep the old ones; drop them before the build begins; keep a half-written extraction; drop every file
`Class:` product
`Invariant:` after a capture whose build began, `--run-dir` holds this build's extraction or none; a file no extraction writes stays, one outside that a link names too; a capture that
began no build changes nothing there
`Proof:` a capture through `main` with a fake `bst`, over an old run directory: extraction refused, cut half way, complete

## Attacks

- Medium: `BGA_BASELINE_RUN_DIR` naming the same directory loses its baseline when the build ends. Accepted: the capture was told to replace it, and
  says that it has no baseline.
- Medium: a SIGKILL half way leaves half an extraction. Closed by the later shape: it stands in a `.extracting-` directory.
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
the guard here                                                      34 passed
a run file that is a link to the user's own                            the link goes, what it leads to stays (Codex, on `4458388d4`)
the four run files                                                  removed once a build has begun; whole after it or none
a script that runs no build, a `bst` that cannot start               the last run's files stay
a link among them, dangling, or to another of them, or made meanwhile  nothing is written or removed through it
an interrupt after the build                                        calls the directory complete only when all four are there
```

### Mutations verified red and reverted (19)

| # | mutation | failed |
|---|---|---|
| M1 | cleared whatever began | 2 |
| M2 | never cleared | 2 |
| M3 | extracted in place | 2 |
| M4 | the target removed, not the link | 5 |
| M5 | a hard link to the user's file emptied | 1 |
| M6 | a link's target emptied | 1 |
| M7 | one that may not be removed not emptied | 1 |
| M8 | a FIFO replaced | 1 |
| M9 | a failed extraction's files kept | 2 |
| M10 | a directory it made kept | 1 |
| M11 | an extraction of fewer files raises | 2 |
| M12 | one file short is whole | 3 |
| M13 | the notice asks for the directory alone | 5 |
| M14 | the error loses the cause | 2 |
| M15 | another file removed | 2 |
| M16 | an empty file is a whole one | 1 |
| M17 | the directory made before it is whole | 2 |
| M18 | the user's `.size` there dropped | 3 |
| M19 | a tidy-up that fails loses the run | 1 |

### Deviation from the Required Fix

The first build cleared a direct capture's files before `bst` was started, and wrote in place. Codex and a fourth breaker pass found that this
removed a file the user had linked there, and an old run where `bst` could not start; both shapes are gone. A run directory that may not be written is
now refused with a warning. `test_interrupt_lifecycle.py` called an empty directory complete; it now writes the four files.
