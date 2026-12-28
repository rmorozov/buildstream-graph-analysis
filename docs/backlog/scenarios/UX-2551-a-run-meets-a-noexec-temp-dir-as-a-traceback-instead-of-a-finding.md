# UX-2551: a run meets a noexec temp dir as a traceback instead of a finding

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-2500 | **Found by:** the robustness read of 2026-12-22 | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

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

A noexec temp dir a program will run from, a missing or refused bwrap, a cgroup a mode needs and cannot have, and on ARM
alone an absent `/nix`, are findings with a remedy, printed before the first build or wipe.

## Out of Scope

Building the helper elsewhere when the temp dir is noexec: the finding names `TMPDIR`.

## Acceptance Test

In a mount namespace with a noexec tmpfs as `TMPDIR`: `bga doctor`, `tools/owner_reading.py` and `bga jobserver doctor`
each name it and start no build; with an executable one they do not. An arms script without bwrap, or with one that is
refused, stops before it writes; one on a noexec `/tmp` runs, because it needs nothing from there.

## Decision

The session's, 2026-12-22, on main 64df99f03 (round 242, lane U).

- The arms scripts are not refused for a noexec temp dir: `UX-2500` read them building under one, and refusing a host
  that works is the wrong half of the same fault. `owner_reading` refuses (its token leg runs a helper there), `bga
  doctor` warns, `bga jobserver doctor` names it in place of a traceback.
- `/nix` is asked on aarch64 alone, and only where no `buildbox-casd` is on `PATH`. The cgroup is asked by `memcap` alone.
- One module, `tools/host_preflight.py`, called by the three scripts before their first `mkdir`; the sandbox and
  scratch checks are `bga doctor`'s own functions, not a second copy.

Declined: a check inside `own_cache.sh` (sourced after the first directories are made).

## Outcome (round 242, 2026-12-22)

**Premise:** held, and one more instance: `UX-2550`'s guard found `bga jobserver doctor` ending in the same traceback.

### After

Real BuildStream 2.8.2 as root in a mount namespace, `/tmp` a noexec tmpfs, a scratch `HOME`:

```text
bga doctor            [warn] tmpdir-executable: nothing runs from the temp dir /tmp: Permission denied
                               -> point TMPDIR at a directory on a mount with exec, such as TMPDIR=$PWD/.tmp
bga jobserver doctor  Error: /tmp/bga-doctor-qfb8j9nj/bga-token would not run: Permission denied. Point TMPDIR at ...
TMPDIR=/tmp owner_reading.py --only tokencost    Not measuring - fix these first ... tmpdir: nothing runs from ...
owner_reading.py --only tokencost                tokencost ok, 1278-1459 us bare, 2387-2754 us client
graviton_arms.sh pairs, REPEATS=1, 60 lines      off 50.62s, auto 48.93s, giant-peak 4 and 4, joined 6/6
```

### Mutations (the guard file)

| mutation | red |
|---|---|
| the temp dir always runs / its finding dropped from the doctor / from the reading | 2 / 1 / 2 |
| the check skipped by `graviton_arms.sh` / `arms.sh` / `calibrate_width.py` | 3 / 2 / 2 |
| the temp dir asked of the arms scripts too (green at first; a cell added) | 1 |
| `/nix` asked on x86_64 / asked past a `buildbox-casd` on `PATH` | 1 / 1 |
| the cgroup never asked | 1 |
| `bga jobserver doctor` back to its traceback | 1 |
| review: `cd` without `-P` / no `PYTHONPATH` / a WARN refuses / the project's own directory unasked | 1 each |
| review: a missing PROJECT says nothing / a named `--helper` blamed on `TMPDIR` | 1 each |

**Review** (two verifiers, before the push): a script reached through a symlink, or under `PYTHONSAFEPATH`, was refused on
a host that works, with `No module named 'tools'`; fixed, both scripts in a cell. `20-forced-width/arms.sh` now asks the
host before it asks for the staged toolchain.

**Codex** (P1 on the pull request): `cgroup.controllers` and `sudo -n true` both read well on a read-only cgroup mount, and
`graviton_arms.sh memcap` went on uncapped when its cap failed. The check now sets the cap on a cgroup of its own, moves a
`sleep` in, and undoes it, `subtree_control` included; the script stops when the cap is not set. Mutations:
the probe left behind 4, memory left enabled 4, `memory.max` / `cgroup.procs` untried 3 / 3, `sudo -n true` alone 7, the
script going on 3, memory disabled where it had been on 1.

**Not read:** the aarch64 arm ran on a stubbed `platform.machine()`, no ARM host. The cgroup steps ran on a real cgroup v2
mount here except `memory.max` and `subtree_control` (this container's memory controller is v1), which a stand-in took.
