# UX-2232: a SIGINT before bst's exec crashes the keeper without D

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-2220 | **Found by:** breaker on the UX-2220 keeper-death fix, round 224, 2026-12-18 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

Between fork and exec, bst's child still has CPython's SIGINT handler, and `_dies_with`'s empty mask delivers a
pending INT, so KeyboardInterrupt is raised inside `preexec_fn`. Popen turns it into `SubprocessError`, which the
keeper's `main` does not catch (only `OSError`): keeper rc 1, D `b''`, "SubprocessError: Exception occurred in
preexec_fn" (a keeper copy paused before `SIG_SETMASK`, then `kill -INT <child>`; the same with TERM gives rc -15 and
D). Tokens are lost, never minted (latch never, final `balanced null`), and the latch conjunction then withholds every
later bst refund of that capture. A user's `pkill -INT` reaches the window.

## Decomposition

surfaces: `tools/jobserver/keeper.py` (`_dies_with`, `main`'s spawn)
input classes: INT, TERM, QUIT to the child before exec; none
guards: a signal to bst's child before exec still ends with D written (bst never ran)

## Required Fix

The child ignores or defers terminal signals until exec, or the keeper treats a failed spawn as "bst never ran" and
writes D.

## Out of Scope

Signals after exec, which bst owns.

## Acceptance Test

A keeper whose child takes SIGINT before exec writes D and exits non-zero naming the spawn failure (container).
