# UX-3102: processes on one storage refuse each other's opens

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 280's breaker, second sighting of its file and class (`UX-2414`), 2026-12-23 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3768; the guard is that row's

**Invariant:** a path the program opened is in the log, or the log says a block or a path was lost.

## Motivation

Three processes made by a raw `clone(CLONE_VM)` on one thread-local storage take one another for a handler inside the hook: 61 to 161 of
6,000 relative paths a run are refused, all in `dropped` (main loses 1,361 to 2,948, unsaid); two lose none. (A fork
child that opens only in a trapped call's handler and exits there loses its paths, on main too: `UX-3100`'s.)

## Decision

None yet. Round 286 made a block, or a call for the cwd, that would be refused wait some 25 ms at most in the life of an image for the word to
go, by main's own rules after it: three sharers lost none of 6,000 where main lost 126. It was taken out after pass eleven: a wait changes what
main refuses into what main does. A trap's handler that finds the word free after a wait goes on to a trapped call with SIGSYS blocked, and the
kernel ends it (41, 43); to know that, the hook would ask for the mask where main asks nothing (`UX-3100`, 34).

What a next design has to meet: a sharer under a trapping filter dies no more often than on main, in each of `writev`, `close`, `getcwd` and
`rt_sigprocmask`; with the wait used up the hook is main's; the count is no page, since that takes an `mmap` main does not make (40).

## Attacks

Breaker, pass nine on round 286's head (2026-12-24), numbered after `UX-3100`'s:

38. High · signal · new · A call for the cwd put the word back one deep, not as it was: a handler that opens on a stack above and then on its own
    nested without end, signal 11. A: main's rule, untouched.
40. Medium · unrun-mode · new · The page for the count was a call main does not make: ended by a filter that kills it. A: a plain count.

Pass ten, on the answer to these, one new High:

41. High · ordering · new · A trap's handler that waited found the word free, and was not refused for its blocked SIGSYS as main refuses it: sharers
    under a filter that traps `writev`, whose handler opens, ended by SIGSYS 190 times of 750, main 110. A: the word counts as found taken: 480
    of 4,200, main 479 of 4,176.

Pass eleven, on that answer, one new High (42 is in `UX-3101`):

43. High · ordering · new · The same at the call for the cwd: `getcwd` trapped, 130 of 600 end, main 35. A: the wait is taken out.

## Decomposition

surfaces: `enter_block`, `read_cwd` in `tools/native_trace/hook.c`
inputs: three and more sharers, absolute and relative; a nested trap, a jump and a timer, which find the same word
gap: an element is called untrusted for reads that nothing stopped

## Required Fix

A sharer is told from a handler.

## Out of Scope

Main's own loss, closed by `UX-3011`; a child that exits inside a trap's handler (`UX-3100`).

## Acceptance Test

Three sharers of 2,000 relative opens each lose none in 10 runs, and under a filter whose handler opens they end by SIGSYS no more often than on main.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3768`](UX-3768-the-hook-refuses-a-thread-s-blocks-after-a-jump-or-a-neighbour-s-on-one-storage.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.
