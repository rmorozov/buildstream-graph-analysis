# UX-2234: a signal the keeper does not forward kills it without D

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** UX-2220 | **Found by:** breaker on the UX-2220 keeper-death fix, round 224, 2026-12-18 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_every_signal_to_the_keeper_ends_with_a_verdict.py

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

## Outcome (round 241, 2026-12-22)

**Premise:** held, and wider: base 16c4f0bd9 died of 19 of the 21 signals tried without running bst's TERM trap.

### The gap, measured

Cells as `(keeper's exit, D's bytes, bst's trap)`; the guard's file run on the base's `keeper.py`: 23 failed, 7 passed.

```text
QUIT, USR2, ALRM, ABRT, SEGV to the keeper     (-3 | -12 | -14 | -6 | -11, b'', '')   bst SIGKILLed, no byte
HUP to the keeper                              (-1, b'N', '')   forwarded as HUP, which bst does not handle
```

### The close, measured

```text
QUIT, HUP, ILL, TRAP, ABRT, BUS, FPE, SEGV, USR2, ALRM, STKFLT, XCPU, VTALRM, PROF, IO, PWR, SYS, RTMIN, RTMAX
                                               (3, b'K', 'SIGTERM')      INT  (3, b'K', 'SIGINT')
$ pytest -q -n 2 tests/unit/test_every_signal_to_the_keeper_ends_with_a_verdict.py
30 passed in 2.17s          (with the bst_patch guard, 6 runs beside 4 busy loops: 83 passed, 1 skipped each)
```

What the wide mask could have broken, by a probe on the real keeper: bst's `SigBlk`, `SigIgn` and `SigCgt` equal a plain
child's (0, 0, 0x400 for `sh`); a real SEGV, ABRT, ILL, FPE or BUS in the keeper still ends it by that signal, with bst
gone and no byte; 3000 queued SIGRTMIN end in -15 and `N`. A blocked signal is queued even where it is ignored, so any
newly taken signal the launcher ignored, sent to the keeper, now ends bst by TERM: HUP under `nohup`, which the base
passed on to a bst that ignored it too, and QUIT, USR2 or any other, which the base's keeper itself ignored.

### Mutations verified red and reverted (5)

| # | mutation | reddened |
|---|---|---|
| A1 | SIGQUIT out of `SIGNALS` | 3 of 30: the kernel census, QUIT to the keeper (`(-3, b'', '')`), QUIT held from before its start |
| A2 | SIGPIPE into `SIGNALS` | 2 of 30: the census, the write to a dead stderr (`(-15, b'K', 'SIGTERMSIGTERM')`) |
| A3 | QUIT forwarded as itself | 2 of 30: QUIT to the keeper (`(-3, b'K', '')`), QUIT held from before its start |
| A4 | INT forwarded as TERM | 2 of 30: INT to the keeper, INT held from before its start |
| A5 | the child keeps the keeper's mask | 3 of 3 (`-k SIGTERM`): TERM never lands |

### Review: two verifiers on a14f884f0

Restores: any signal in `SIGNALS` but INT and USR1 reaches bst's group as TERM, the real-time ones between the two ends
included: one keeper now takes all 31 in turn over a bst that outlives a TERM.

| # | mutation | reddened |
|---|---|---|
| R1 | SIGRTMIN+7 mapped to KILL | 1 of 33: the real-time range, at signal 41 |
