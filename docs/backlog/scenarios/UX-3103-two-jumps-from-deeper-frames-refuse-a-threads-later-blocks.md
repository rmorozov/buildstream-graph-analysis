# UX-3103: two jumps from deeper frames refuse a thread's later blocks

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 280's breaker, second sighting of its file and class (`UX-2414`), 2026-12-23 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3768; the guard is that row's

**Invariant:** a path the program opened is in the log, or the log says a block or a path was lost.

## Motivation

The hook knows a block that was jumped out of by its frame. Two jumps out of blocks from successively deeper frames leave the word two
deep, and every block from a still deeper frame is refused, said by `dropped`: 192 of 200 paths where the jumps are forced, main 200
unsaid. A timer met it, or a jump at the question about the mask, in 1 of 11 runs: 13,082 of 19,954 paths. The same holds for `getcwd`.
A handler with every signal blocked that opens a relative path while the thread is in `getcwd` is refused too: 16 to 29 of 62 to 96.

## Decision

None yet. Round 286 tried to know a jump by the stack: no frame of a trap between the block found and the one that asks. The absence of a frame
proves nothing (`UX-3100`, Attacks 20 and 27 to 29: a handler with a large frame, or one that rewrites the saved registers, nested without
end), so a cure needs evidence that a jump was made. A thread that jumps is said by `dropped`; main lost the paths unsaid before `UX-3010`.

## Decomposition

surfaces: `enter_block`, `read_cwd` in `tools/native_trace/hook.c`
inputs: jumps from ever deeper frames; a full `sa_mask`; absolute and relative
gap: an element is called untrusted for one signal at the wrong moment

## Required Fix

A dead block is told from a live one below it.

## Out of Scope

A jump with SIGSYS blocked under a filter.

## Acceptance Test

The forced case loses none of 200, and `UX-3010`'s cells of filters stay as they are.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3768`](UX-3768-the-hook-refuses-a-thread-s-blocks-after-a-jump-or-a-neighbour-s-on-one-storage.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.
