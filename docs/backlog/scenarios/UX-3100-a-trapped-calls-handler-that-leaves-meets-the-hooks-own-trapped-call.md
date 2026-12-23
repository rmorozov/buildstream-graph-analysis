# UX-3100: a trapped call's handler that leaves meets the hook's own trapped call

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 280's design pass, 2026-12-23, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

**Invariant:** the hook never changes the exit of the program it watches.

## Motivation

A seccomp filter traps `read`, `write`, `close`, `openat` or `writev`, and the program's SIGSYS handler calls `_exit(161)`. SIGSYS is blocked in
its own handler, the hook writes END or the window there by the same trapped call, and the kernel ends a program that blocks
a trap it has a handler for: exit 159 for 161, with `--trace-opens` off too. `UX-3010` answered it three ways and took each back: a
question about the handler, one about the filter and an unblocked SIGSYS each ended a program that main does not
(its Attacks 14 and 17 to 20).

## Decomposition

surfaces: `write_trace_line`, `leave_window`, `hold_block` in `tools/native_trace/hook.c`
inputs: a trapped call whose handler leaves, for each of the five calls, opens on and off; the same with a jump that keeps SIGSYS blocked
gap: an instrument ends the build it watches

## Required Fix

Such a program keeps its exit, by no call the hook does not make today and with no change to the program's mask.

## Out of Scope

A filter that kills (`UX-3013`).

## Acceptance Test

For each of the five calls, opens on and off, a handler that leaves with 161 does; `UX-3010`'s 1,136 cells stay no worse than main.
