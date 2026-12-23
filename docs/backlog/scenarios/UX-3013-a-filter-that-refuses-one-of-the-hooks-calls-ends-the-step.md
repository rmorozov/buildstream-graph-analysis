# UX-3013: a filter that refuses one of the hook's calls ends the step

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 274's breaker, second sighting of its file and class (`UX-2414`), 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/native_trace/hook.c` · unrun-mode

**Guard:** none — open; the Acceptance Test names the guard to write

**Invariant:** the hook never changes the exit of the program it watches.

## Motivation

The hook makes `openat`, `write`, `writev`, `rt_sigprocmask` and `close` in the program it watches, and a seccomp filter that kills on
one the program itself never makes ends it with 159. Seen: `write` in a musl program, whose `printf` uses `writev`; `fallocate` in the
constructor, under an inherited filter (round 271); `writev` with `--trace-opens`, at a full window or a contended open.

## Decomposition

surfaces: `write_log`, `allocate` in `tools/native_trace/hook.c`
inputs: a filter that kills, traps or refuses each call the hook makes
gap: an instrument ends the build it watches

## Required Fix

State which calls a traced program's filter must allow, or make none it does not.

## Out of Scope

A filter that kills on `openat`.

## Acceptance Test

The musl case keeps its exit, or `bga doctor` names the calls.
