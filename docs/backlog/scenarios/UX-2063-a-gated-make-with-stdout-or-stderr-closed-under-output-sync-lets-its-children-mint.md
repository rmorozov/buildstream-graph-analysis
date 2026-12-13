# UX-2063: a gated make with stdout or stderr closed, under output sync, lets its children mint

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-2059 | **Found by:** round 219 breaker design pass 4, 2026-12-13 (breakE/NOTES4.txt) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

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

A gated make's pool never lands on fds 0-2, and a recipe writing to a closed stdout or stderr still fails as with
plain make.

## Out of Scope

- A sandbox with no /dev/null: declined, bst always provides one.

## Acceptance Test

The closed-fd-1 and closed-fd-2 cells under `-Orecurse` peak at 4 with the gate verified loaded on 4.2.1 and 4.3, and
a recipe `echo x` with stdout closed ends rc 2 as with plain make.
