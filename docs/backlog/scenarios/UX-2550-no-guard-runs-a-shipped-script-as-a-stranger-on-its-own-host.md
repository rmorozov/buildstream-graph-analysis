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
