# UX-3089: a filter that kills `close(-1)` ends the program under capture

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** Codex on #502, 2026-12-24; Ruslan merged #502 as it was and asked for this row | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3769; the guard is that row's

## Motivation

Since `UX-3010` the hook asks `close(-1)` before each block it writes, so that a filter which traps `close` enters its handler while the
program's own signal mask still stands. A step whose seccomp filter allows `close` but kills it for the argument -1 ends there. The
program below installs that filter and returns 0 (gcc 13.3.0, `LD_PRELOAD` of each revision's `hook.c`):

```text
no hook                          exit 0
e4b788a2a, before #502           exit 0, opens off and on
396c33d9c, #502 merged           exit 159 (SIGSYS), opens off and on; the log lacks its END
```

`bga doctor`'s `hook-calls` names the system calls and not their arguments, so a filter that allows them all still ends the step.
No build tool with such a filter is known.

## Decomposition

surfaces: `hold_block` in `tools/native_trace/hook.c`; `HOOK_CALLS` in `tools/bga_doctor.py`
input classes: a filter that kills `close(-1)`; one that traps `close` whole, with a handler that jumps; none; opens off and on
guards: a program under each filter ends as it does with no hook

## Required Fix

A program under a filter on the argument -1 ends as it does with no hook, and a filter that traps `close` still strands neither the
log's descriptor nor the program's mask. Where both cannot be had, the doctor's line names the argument.

## Out of Scope

A filter that refuses a call the hook cannot do without (`UX-3013`).

## Acceptance Test

The program above exits 0 under the hook, opens off and on, and the cells of `UX-3010` that trap `close` stay green. Asking `close(-1)`
again without a condition reddens the first.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3769`](UX-3769-a-program-that-passes-alone-ends-or-hangs-under-the-hook.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.
