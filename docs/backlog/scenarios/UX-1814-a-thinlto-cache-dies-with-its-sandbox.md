# UX-1814: the ThinLTO cache directory does not outlive the sandbox, and what persisting it saves a DTLTO relink is not read

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1653` | **Found by:** Ruslan's element-splitting thread, 2026-12-05 ([graph-narrowing.md](../../design/graph-narrowing.md); prototype in /mnt/project-files/element-splitting-2026-12-05/) | **Serves:** R1, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — a reading row; its numbers are recorded with host and repeats

## Motivation

lld 22 probes its own ThinLTO cache under DTLTO and leaves cached backends out of the job list it hands the distributor, so the distributor needs no cache of its own. What is missing is persistence: `--thinlto-cache-dir` lives inside the sandbox. A REAPI lookup keyed on inputs and arguments would never hit, because job paths embed lld's PID.

## Decomposition

Surfaces: `UX-1653`'s DTLTO arms (`tests/dtlto_arms.py`, pinned clang/lld 22.1.8); a cache directory that survives the sandbox (a cache-backed mount, or stored and restored as a CAS directory). Input classes: first link; relink after a one-module change; relink with no change.

## Required Fix

Read a relink after a one-module change with the cache persisted and without, beside `UX-1653`'s arms: backends run, link wall, cache size.

## Out of Scope

Changing BuildStream to persist the directory; the reading decides whether that is worth a row.

## Acceptance Test

With the cache persisted, a one-module relink runs fewer backends than the unpersisted arm, which runs all; the count is recorded (the changed module and its importers), with host and repeats. A 16-core owner arm for the wall is optional.
