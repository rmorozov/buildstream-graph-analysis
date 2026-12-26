# UX-1943: a status path linked to /dev/stdout makes the status dump raise where the old write went into the pipe

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's brk402 finding 4 on PR #402 head c388a190 (`/mnt/project-files/steward-breaker-2026-12-04/brk402/REPORT.md`, `h.py`); new in round 209 | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** none — read again on `e9256cf33` and gone; no code changed here

## Motivation

UX-1826's `_dump_status` realpaths the target before `mkstemp` beside it. A status path that is a symlink to
`/dev/stdout`, with stdout a pipe, resolves to `/proc/PID/fd/pipe:[N]`, and the temp name beside it does not exist:
`FileNotFoundError: '/proc/PID/fd/pipe:[N].xxxx.tmp'` (1/1). Main's `open(path, "w")` wrote the JSON into the pipe.
FIFO, symlink-to-FIFO and symlink-to-regular targets hold. Reach is low: the paths are `OUTPUT.*.json`, so a user
must pre-make the link.

## Decomposition

surfaces: `_dump_status`/`_replace_status` in `tools/bst_native_build_tracer.py`
guards: a dump through a link to a pipe fd
gap: a resolved path that names no directory entry
track: bounded

## Required Fix

In `tools/bst_native_build_tracer.py`, a target whose resolved path is not a regular file (or whose directory cannot hold a temp) is written in place, as a non-regular target already is.

## Out of Scope

the device-node case (fixed in UX-1826); the full-disk residue (UX-1935).

## Acceptance Test

a status path linked to `/dev/stdout`, stdout a pipe: the JSON arrives on the pipe, rc 0. Mutation: the resolved-path check removed (red).

## Outcome (round 325, 2026-12-26) — 🟢 Done

No longer happens on main. No code changed in this round, so no mutation.

Read again on `e9256cf33` (gone): status path linked to /dev/stdout, `_dump_status` piped to cat.

```text
{"a": 1} rc=0
```

Control: 2a2d3144c tree: FileNotFoundError '/proc/N/fd/pipe:[...].tmp'.
