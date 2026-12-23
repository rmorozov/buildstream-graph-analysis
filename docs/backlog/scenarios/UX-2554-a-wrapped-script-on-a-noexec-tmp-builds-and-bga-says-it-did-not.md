# UX-2554: a wrapped script on a noexec /tmp builds, and bga says it did not

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-2551 | **Found by:** round 242's guard audit, then a real run | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_host_that_cannot_run_it_is_told_before_the_run.py`

## Motivation

`bga wrap` over a script puts its `bst` shim in the temp dir. On a noexec one the shell passes over the shim, finds the
real `bst`, and the whole build runs unrecorded. Read with BuildStream 2.8.2, `/tmp` a noexec tmpfs:

```text
$ bga wrap . b.log -- sh -c 'bst build a.bst'
    Build Queue: processed 1, skipped 0, failed 0
Error: `sh -c bst build a.bst` exited 0 without running `bst build`, so there was no build to capture. ...
rc 2
```

With an executable `/tmp` the same line records the build and exits 0. `bga doctor` warns of the temp dir since `UX-2551`.

## Decomposition

surfaces: `tools/bst_run_wrapped.py`, `tools/host_preflight.py`
input classes: noexec temp dir with a script; with `bst` named directly, which needs no shim; an executable temp dir
guards: the script form refuses before the build starts and names the temp dir; the direct form still runs
gap: the block above, on main

## Decision

```text
Route:     `run_wrapper_command` runs the shim once (`bst --bga-shim-runs`, which exits before any import) before it removes
           an earlier log or starts the command. A shim that does not run is a `NoBstBuild` of its own words: the
           directory, the OS's reason, and TMPDIR where the directory was the temp dir. Every caller returns 2 for it.
Rejected:  `os.access`: it answers for the mount, not for an interpreter that is gone or a policy that refuses.
Files:     tools/bst_run_wrapped.py
Size:      20
Guard:     test_a_host_that_cannot_run_it_is_told_before_the_run.py
Mutation:  drop the probe
Class:     product (R1, R4)
Invariant: none
```

## Required Fix

A shim that cannot run is a refusal before the build, naming `TMPDIR`, never an hour of build and a wrong sentence.

## Out of Scope

`bga snapshot` and `bga capture run`, whose shim sits in the project's `.bga/tmp` and is checked by the doctor.

## Acceptance Test

The command above on a noexec `/tmp`: exit 2, the temp dir named, and no `bst build` started.

## Outcome (round 260, 2026-12-23) — 🟢 Done

**Premise:** held.

### The gap and the close, measured

`TMPDIR` a noexec tmpfs, `bga wrap . b.log -- sh -c 'bst build a.bst'` (`acc.py`):

```text
main   built; Error: `sh -c bst build a.bst` exited 0 without running `bst build`, so there was no build to capture. exit 2
here   Error: nothing runs from the temp dir NX (Permission denied), so the wrapper would pass it over and the build would
       not be recorded. Point TMPDIR at a directory on a mount with exec. No command was started. exit 2, no build
```

### Mutations verified red and reverted

3: no probe, a probe with no deadline, the TMPDIR remedy given for a shim that fails for another reason.

### Deviation from the Required Fix

Wider: every caller of the wrapper probes. A script that never runs `bst build` is refused there too; it ended in exit 2 before.
