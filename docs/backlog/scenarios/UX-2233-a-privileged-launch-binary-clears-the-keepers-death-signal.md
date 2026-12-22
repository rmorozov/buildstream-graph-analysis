# UX-2233: a privileged launch binary clears the keeper's death signal

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** UX-2220 | **Found by:** breaker on the UX-2220 keeper-death fix, round 224, 2026-12-18 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`PR_SET_PDEATHSIG` is cleared when exec runs a setuid, setgid or file-capability binary, so a SIGKILLed keeper leaves
such a launch binary alive: a `g+s nogroup` copy of `sleep` stayed in S after `kill -9` of the keeper, while
`/bin/sleep` went to Z. bst is a Python entry point, so this bites only a privileged wrapper.

## Decomposition

surfaces: `tools/jobserver/keeper.py`, `tools/jobserver/bst_patch.py`'s launch resolution
input classes: plain, setgid, file-capability launch binary
guards: a privileged launch binary is refused or reported before the capture starts

## Decision

UX-2232's Decision (round 241) carries this row; its Guard names this row's cells.

## Required Fix

The patch's preflight refuses (or names) a launch binary whose exec would clear the death signal.

## Out of Scope

Privilege changes bst makes after exec.

## Acceptance Test

A `bst` whose `#!` interpreter is setgid to another group is refused by the preflight with one line naming why; a setgid
script, which keeps the death signal, is not (container). Reworded in round 241: the kernel ignores a script's own bits.
