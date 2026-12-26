# UX-3774: a signal leaves a directory, a mount or a process behind

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 325, joining Lows of one cause by the owner's rule of 2026-12-26 (`UX-3751`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `capture` · mixed-files, `tracer` · mixed-files, `report` · mixed-files, `capture` · slow

**Guard:** none — open, no guard named yet

## Motivation

What a command makes before a signal comes is not always taken back: the unpacked copy of a bundle, a snapshot's directory, a FUSE mount in BuildStream's cache, a process of the `bst show` beside the build. On a build host that runs hundreds of captures these add up. `UX-3752` is about the files of one capture's folder and not about these.

The lines that wait with it: `dev_lows.py --group capture mixed-files`, `dev_lows.py --group tracer mixed-files`, `dev_lows.py --group report mixed-files`, `dev_lows.py --group capture slow`.

## Joined

Closed into this row in round 325; each file keeps its case and its reading.

- [`UX-2434`](UX-2434-a-show-descendant-that-hops-or-calls-setsid-escapes-the-session-sweep.md) a show descendant that hops or calls setsid escapes the session sweep, which has no wall bound. *Filed after 2026-12-13, not run again.*
- [`UX-3740`](UX-3740-a-viewed-bundle-leaves-its-copy-when-the-viewer-is-ended.md) `bga view` on a bundle leaves its unpacked copy behind when a signal ends it. *Filed after 2026-12-13, not run again.*

## Decomposition

surfaces: `bga/bundle.py`, `tools/bga_snapshot.py`, `tools/process_tree.py`, `tools/bst_show_beside.py`
inputs: each joined row's case and each line of the group
track: judgement: one cause, so one design first; a case that turns out to have another cause leaves the row

## Required Fix

What a command creates is named at once in one place, and the owner of its signals takes it back at any end that it lives to see.

## Out of Scope

A case that only a contrived program meets: it ends as dropped with that reason (`dev_lows.py --end`).

## Acceptance Test

Each case under SIGINT and SIGTERM: no directory, no mount and no process of ours is left. Mutation: one of them not named.
