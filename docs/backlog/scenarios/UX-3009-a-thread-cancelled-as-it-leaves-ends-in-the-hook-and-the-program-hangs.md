# UX-3009: a thread cancelled as it leaves ends in the hook and the program hangs

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 274's breaker, 2026-12-23, pre-existing | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_threads_that_open_at_once_lose_no_path.py`

**Invariant:** the hook never changes the exit of the program it watches, and never hangs it.

## Motivation

The hook opened its log and `/proc/self/cmdline` with libc's `open`, `read` and `close`, where a pending cancel takes effect. A
thread that was cancelled and then calls `_exit(7)`, `exit(7)` or an exec, none of which ends a thread, ended in the hook:

```text
                 bare    main in pthread_join    main in pause()
_exit, exec      7       0                       hangs
exit             7       0                       hangs, with opens off too
```

Under `UX-3003` a thread that ends there also keeps the window's lock, and each later open writes a block of its own: 100,001
blocks for 5 paths opened 20,000 times.

## Decomposition

surfaces: `write_trace_line`, `frame_argv`, `write_lines` in `tools/native_trace/hook.c`
inputs: a cancel pending at `_exit`, `exit`, an exec and a full window; opens on and off
gap: an instrument ends or hangs the build it watches

## Required Fix

No call the hook makes itself is a cancellation point.

## Out of Scope

Asynchronous cancellation.

## Acceptance Test

The three exit 7 and log their path. A mutation back to `open` reddens each.
