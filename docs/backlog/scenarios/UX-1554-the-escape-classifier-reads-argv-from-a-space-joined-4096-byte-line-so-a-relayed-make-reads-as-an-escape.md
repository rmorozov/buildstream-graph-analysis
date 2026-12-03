# UX-1554: the escape classifier reads argv from a space-joined 4096-byte line, so a relayed make reads as an escape

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** `UX-1542`, `UX-1543` | **Found by:** the round-184 breaker pass 3 (F1, F2) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the repro below is the reproduction, written as a test when the fix lands

## Motivation

The hook joins argv with spaces into a 4096-byte buffer (`hook.c:691-703`); `program_argv` splits it on whitespace.
The wrapper reads the real argv, so the two disagree (round-184 scratchpad, `breaker3-184.md`, `rec3.py`):

```text
make NINJAFLAGS='-v -j8' -f Inner.mk (no -j, in the relay)   escape, width 8, width_used 8; 4 tools at once
$(MAKE) V0=<60 x> .. V69=<60 x> -j4 (relayed)                 escape, width None; foreign auth = the relay's pipe
```

Both are false escapes. Older than round 184's scanner port.

## Decomposition

surfaces: `tools/native_trace/hook.c` START line; `program_argv` in `tools/native_trace/pool_escapes.py`
guards: neither case is named an escape
gap: argv framing and length in the START line
track: judgement, systems

## Required Fix

Frame argv so a word keeps its spaces, and mark a truncated line; a truncated make argv reads its width as unknown,
and a process on the relay's own pipe is never an escape.

## Out of Scope

Forms set only through `MAKEFLAGS` (`UX-1542` reports them).

## Acceptance Test

Both inputs above: no escape, peak <= min(N, P). Mutations: split on whitespace (red); drop the truncation mark (red).

## Outcome
