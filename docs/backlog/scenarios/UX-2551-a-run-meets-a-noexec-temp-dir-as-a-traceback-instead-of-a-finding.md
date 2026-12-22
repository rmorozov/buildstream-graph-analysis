# UX-2551: a run meets a noexec temp dir as a traceback instead of a finding

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-2500 | **Found by:** the robustness read of 2026-12-22 | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_host_that_cannot_run_it_is_told_before_the_run.py`

## Motivation

`UX-2500` moved the owner's reading off a noexec `/tmp`. A caller whose own `TMPDIR` is noexec still gets the token
helper's `PermissionError` traceback minutes in, and `bga doctor` says `TMPDIR is absolute`, ok. The arms scripts, run by
hand, check no prerequisite: without bwrap the first `bst build` fails, after the wipe and the staging.

## Decomposition

surfaces: `tools/bga_doctor.py`, `tools/owner_reading.py`, `examples/own_cache.sh`, `graviton_arms.sh`, `examples/20-forced-width/arms.sh`, `examples/11-serial-giant/calibrate_width.py`
input classes: `TMPDIR` unset, executable, noexec, missing; bwrap absent and refused; a cgroup needed and not given; ARM without `/nix`; x86_64 without `/nix`
guards: each host fault is named before any build; a host without the fault is never refused
gap: the traceback on main, the finding after

## Required Fix

A noexec temp dir, a missing or refused bwrap, a cgroup a mode needs and cannot have, and on ARM alone an absent `/nix`,
are findings with a remedy, printed before the first build or wipe.

## Out of Scope

Building the helper elsewhere when the temp dir is noexec: the finding names `TMPDIR`.

## Acceptance Test

In a mount namespace with a noexec tmpfs as `TMPDIR`: `bga doctor`, `tools/owner_reading.py` and one arms script each name
it and start no build. The same three with an executable one do not.
