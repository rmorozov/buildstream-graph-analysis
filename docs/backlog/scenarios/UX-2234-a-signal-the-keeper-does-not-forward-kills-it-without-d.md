# UX-2234: a signal the keeper does not forward kills it without D

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** UX-2220 | **Found by:** breaker on the UX-2220 keeper-death fix, round 224, 2026-12-18 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

QUIT, USR2 or ALRM to the keeper are not in its `SIGNALS`, so the default action kills it without forwarding: bst
then dies by PDEATHSIG's SIGKILL with its TERM trap unrun, and no D is written (keeper rc -3/-12/-14, bst Z). Tokens
are lost, never minted; before the death-signal fix bst lived on as an orphan, D missing either way.

## Decomposition

surfaces: `tools/jobserver/keeper.py` `SIGNALS`
input classes: QUIT, USR2, ALRM, HUP to the keeper
guards: each such signal is forwarded to bst's group (or ignored), and the keeper drains and writes D

## Decision

UX-2232's Decision (round 241) carries this row; its Guard names this row's cells.

## Required Fix

Every catchable signal whose default action terminates is forwarded or ignored by the keeper.

## Out of Scope

SIGKILL and SIGSTOP, which cannot be caught.

## Acceptance Test

SIGQUIT to the keeper of a running stand-in bst ends with bst's TERM trap run and D written (container).
