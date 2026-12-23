# UX-2530: under gnome-session-inhibit the pool stops while bst still builds

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 241's breaker on UX-1931, real BuildStream 2.8.2, 2026-12-22 (`leader.py wt gnome INT`; the base does the same and leaves 22 processes) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`--inhibit` on a GNOME machine launches `gnome-session-inhibit ... bst build`, which puts its child in a process group
of its own. bga signals the group it started, so an interrupt ends the inhibitor and never reaches bst: bga reads "the
build ended", the pool's status landed at 0.53 s while bst, casd, 3 `buildbox-run` and 6 `bwrap` were alive, and
`build.log` has no Pipeline Summary. Since UX-1931 the final sweep ends the tree, after the report. `systemd-inhibit`
alone and `--bst-patch jobserver --inhibit` are not affected.

## Decomposition

surfaces: `tools/bst_run_wrapped.py` (`_stop_build`, `start_build`), `bga/suspend.py` (`inhibit_argv`)
input classes: systemd-inhibit; gnome-session-inhibit; both; a launcher that forks and changes group
guards: a fake inhibitor whose child is in its own group: bst takes SIGINT and has ended before pool.stop

## Required Fix

The stop signals and waits for bst itself, not only the process bga started, when a launcher stands between them.

## Out of Scope

Which inhibitor is chosen.

## Acceptance Test

A fake inhibitor that starts its child with setpgid, one SIGINT: the fake bst prints its summary and has exited before
the pool's first stop row. Dropping the wait for bst reddens it (container).
