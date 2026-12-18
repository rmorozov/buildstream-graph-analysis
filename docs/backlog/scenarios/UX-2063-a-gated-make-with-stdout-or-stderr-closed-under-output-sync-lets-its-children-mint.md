# UX-2063: a gated make with stdout or stderr closed, under output sync, lets its children mint

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-2059 | **Found by:** round 219 breaker design pass 4, 2026-12-13 (breakE/NOTES4.txt); round 219 breaker build pass 2 on 12aeea926, 2026-12-13: (a) a stale or unclean auth word ahead of ours, e.g. MAKEFLAGS ` --jobserver-auth=fifo:/tmp/gone-GMfifo1 --jobserver-auth=fifo:/proc/self/fd/700`, stops the fill; with fds 1-2 closed, 4.4.1 writes "make: *** ... Error 2" into its pool: tokens 35/3; (b) a make under `bga-token relay` (no preload) with fds 1-2 closed: 4.4.1 peak 12, tokens 35/3, on base too; both pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the guard is the closed-stdio cell of the trust-rule walk with every `-O` mode

## Motivation

A gated make whose fd 1 or 2 is closed mints its own pool onto that fd; output sync (`-Orecurse`) replaces it in
each child, so the children's auth names a log pipe, is refused, and their `-j8` mints. Breaker `h2.py closefds=1`
(or 2) `oj="-j8 -Orecurse" k=2 plus=+ jobs=6 pool=4`, gate verified loaded: 4.3 peaks 12 on main and on lane E's
fix6, for fd 1 and fd 2; 4.2.1 peaks 12 with fd 1 closed. Controls peak 4: 4.4.1, stdio open, gateless, no `-O`.
UX-2059's design fills a closed fd 0 with /dev/null in a gated make (stdin closed: 9 -> 4); filling fds 1 and 2 was
rejected because a recipe's write to a closed stdout would then succeed (rc 0 where plain make gives rc 2).

## Decomposition

surfaces: jsgate.c's constructor (fd filler), the pool's placement in make
input classes: fd 0, 1, 2 closed, singly and together; `-O` none, line, target, recurse; make 4.2.1, 4.3, 4.4.1
guards: closed-stdio cells of the trust-rule walk, gate verified loaded
track: judgement - move make's pool off fds 0-2 without changing what a recipe's own stdio does

## Required Fix

A gated make's pool never lands on fds 0-2, on any route that mints it: the jsgate preload, a `bga-token relay` make
with no preload (Found by (b)), and an unsure auth word ahead of ours (Found by (a)); and a recipe writing to a closed
stdout or stderr still fails as with plain make.

## Out of Scope

- A sandbox with no /dev/null: declined, bst always provides one.

## Acceptance Test

The closed-fd-1 and closed-fd-2 cells under `-Orecurse` peak at 4 with the gate verified loaded on 4.2.1 and 4.3, and
a recipe `echo x` with stdout closed ends rc 2 as with plain make.

## Notes

- 2026-12-13 (round 219): UX-2059's fill (131689e68) closes the gated clean-auth cells: peak 12 -> 4, and 4.4.1 tokens
  35/3 -> 3/3, across all close sets and `-O` modes (guard:
  `test_a_gated_make_with_stdio_closed_keeps_its_pools_width`). Both cases in Found by remain; the row stays open.
- 2026-12-18 (round 228, held for a design round): four answers, each attacked by the breaker, each opened a new High,
  because jsgate predicts the path make will open before make has parsed its flags. (1) The relay hands a pair when a
  stdio is closed: relayed plain lines mint, peak 12 (reverted; the -Orecurse fds 1+2 cell is `UX-2291`). (2) A dead
  `fifo:` word kept and filled, the fill undone if a kept path resolves after it (`08c9cfbf4`): fixed the 9 gated
  cells; a relative word under `-C` spun 1.42 s; made unsure, every relative dead word lost the fill (27 of 36 cells).
  (3) The architect's last-word route (`ca78852a9`): getopt's `-o X`, the first-word rule and newlines hide make's
  real last word, 4.4.1 spins. (4) Walk every absolute word (`bfb722356`): a live vault behind `/proc/<pid>/fd` or a
  `-- X=fifo:/dev/stdout` variable undoes the fill, 4.2.1/4.3 peak 12; a blank inside an argv path is missed. The
  guard cells of (2)-(4) are in `bfb722356`'s guard file. Route for the design: decide at make's own `open()` of its
  auth path (jsgate is already in make), not before `main`. Related: `UX-2292`, `UX-2294`..`UX-2296`.
