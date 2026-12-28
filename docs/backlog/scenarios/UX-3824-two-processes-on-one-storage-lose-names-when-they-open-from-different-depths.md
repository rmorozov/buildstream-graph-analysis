# UX-3824: two processes on one storage lose names when they open from different stack depths

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 328's breaker, `tools/native_trace/hook.c` | **Serves:** a reader of a capture's open records | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

A `CLONE_VM` child and its parent do 3,000 relative opens each from frames 0 to 3 KiB apart: 0 to 322 of 6,000 are lost, in 11 of 12 runs (main: 24 to 423, in
12 of 12). After the child exits, the parent's opens against a directory descriptor are named 0 times of 200: one sharer read the other's mark as the
earlier value and wrote it back after the other had left, and `read_descriptor` refuses while the mark is set. A `siglongjmp` out of a handler does it in one
thread (10 of 12 runs). Each lost open is counted in `dropped`, and no path was wrong in 96 runs. `UX-3667`'s test opens from one depth.

## Decomposition

surfaces: `tools/native_trace/hook.c` `read_cwd`, `read_descriptor`
inputs: two sharers at one and at different depths; a jump out of a handler; a sharer killed inside
track: judgement: who clears a mark whose owner left

## Required Fix

The mark ends clear once no one is inside, whoever wrote it last.

## Out of Scope

The count of dropped opens, which held.

## Acceptance Test

`UX-3667`'s test with the two at different depths loses none; the parent's 200 later opens are all named.
