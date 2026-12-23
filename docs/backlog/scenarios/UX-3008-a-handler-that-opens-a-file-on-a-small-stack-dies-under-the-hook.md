# UX-3008: a handler that opens a file on a small stack dies under the hook

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 274's design pass, 2026-12-23, pre-existing since `UX-0865` | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_threads_that_open_at_once_lose_no_path.py`

**Invariant:** the hook never changes the exit of the program it watches.

## Motivation

`record_open` in `tools/native_trace/hook.c` kept two `PATH_MAX` buffers in its frame, 12,384 bytes, and gcc probes them at entry,
so also with `--trace-opens` off. A handler on an 8,192-byte `sigaltstack` (the old `SIGSTKSZ`) that opens a file:

```text
                      without the hook     under it
opens on and off      exit 0               SIGSEGV, exit 139; 0 from 16,384 bytes on
```

## Decomposition

surfaces: `record_open`, `normalize_abs_path` in `tools/native_trace/hook.c`
inputs: an absolute path, a relative one; opens on and off; a stack of 8 KiB
gap: an instrument ends the build it watches

## Required Fix

An open of an absolute path takes no buffer of the program's stack, and a relative one takes one.

## Out of Scope

A stack too small for one path.

## Acceptance Test

The handler above exits 0 with opens on and off, and its path is logged. A mutation that puts 8 KiB back reddens it.
