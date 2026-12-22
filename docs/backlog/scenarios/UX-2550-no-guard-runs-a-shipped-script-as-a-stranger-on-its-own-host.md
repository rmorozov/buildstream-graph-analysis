# UX-2550: no guard runs a shipped script as a stranger on their own host

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-2500 | **Found by:** the robustness read of 2026-12-22, after Ruslan's `tools/owner_reading.py` run met three host assumptions in one evening | **Serves:** R4, R5 | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_shipped_program_keeps_to_its_own_directory.py`

## Motivation

`UX-2500` fixed three instances: a cold arm's `rm -rf` on the caller's BuildStream cache, a `/nix` demanded on x86_64, a
helper built in and run from `/tmp`. Its guard names those scripts and those paths. Nothing runs the rest of what bga
ships on a person's host, so the next script that assumes a throwaway runner is found the same way.

## Decomposition

surfaces: `tests/host_watch.py` (new), `tests/installed_command_sweep.py`'s invocations, every tracked `*.sh` and `__main__` module under `examples/` and `tools/`
input classes: a write, a delete, a rename out, an exec from the temp dir, a leftover there, a host path looked at and not declared; through a relative path, a child, a symlink
guards: each shipped program under strace with a scratch `HOME`; a new one with no entry fails
gap: `UX-2500`'s three defects put back, each red

## Required Fix

Every program bga ships either runs in the guard or carries the reason it cannot, and a run fails on any write or delete
outside its own directory, any exec from the temp dir, and any host path it did not declare.

## Out of Scope

What BuildStream itself writes: `bst` is a stand-in that writes the cache it is handed. `tools/dev_*.py`, which edit this
repository by design and are run by its developers alone.

## Acceptance Test

`UX-2500`'s three defects restored one at a time, each red here and naming the path; then a new script with no entry, red.

## Decision

The session's, 2026-12-22, on main 64df99f03 (round 242, lane U).

- The instrument is `strace`, not a directory diff: it reads the attempt, so `rm -rf X || true` on an empty home is a
  fault. A diff of the home is a second reading, for what the trace's parse misses.
- noexec is read as an exec, or an executable map, of a file under `/tmp`. A real noexec mount is `UX-2551`'s guard.
- `bga` commands come from `tests/installed_command_sweep.py`, arms modes from the script's own usage line: a new one
  is run without an entry. The list of what ships is `UX-2500`'s census file, which every selection already runs.
- What cannot run in a test (the network, a CI token) sits in `UNRUN` with its reason.

Declined: a container or an overlay per program (hides the attempt, names no process); `ptrace` of our own.

## Outcome (round 242, 2026-12-22)

**Premise:** held. The guard's first runs found two defects no row had: `bga jobserver doctor`'s traceback on a noexec
temp dir (`UX-2551`) and `tests/subpool_measure.py tokens` leaving a directory in `/tmp`, a leg of the owner's reading.

### After

110 cells, 141.04 s alone at `-n 0`, 50 s at `-n 4` on 4 cores; `large`. Needs `strace`, which CI's `test` jobs install.

`stage_cpp_toolchain.sh` is in `UNRUN` (it fetches 617 MB); run once by hand under the watch: 562,965 events, 85 s, every
write in the clone or `~/.cache/bga/nix-store`, its documented store.

Real BuildStream 2.8.2, `/tmp` noexec, a home holding a BuildStream cache and data of its own with one file each:
`owner_reading --only tokencost` wrote only under `~/.cache/bga`, `graviton_arms.sh pairs` nothing in the home at all,
and both files were still there. `bga doctor PROJECT` loads the project through the caller's own cache, by design.

### Mutations

| mutation | red |
|---|---|
| `UX-2500`'s wipe in `own_cache.sh`, read through `graviton_arms.sh` / `arms.sh` | committed cells |
| the same with `XDG_*` unset; the helper built in `/tmp`; `/nix` asked on x86_64 | committed cells |
| a new script in no table | committed cell |
| the watch: an exec from the temp dir unread / looks unread | 3 / 2 |
| symlinked parents, rename sources, refused calls, executable maps, leftovers: each unread | 1 each |
| a fork's cwd / `chdir` / `chmod` / the second reading: green at first, cells added, then | 1 / 2 / 1 / 1 |

**Deviation:** the arms scripts' `for i in 1 2 3` runs once in the guard's copy; a repeat starts nothing the first did not.
