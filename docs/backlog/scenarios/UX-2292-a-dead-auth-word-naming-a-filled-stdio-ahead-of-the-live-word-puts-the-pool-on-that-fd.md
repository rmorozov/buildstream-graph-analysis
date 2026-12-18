# UX-2292: a dead auth word naming a filled stdio ahead of the live word puts the pool on that fd

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 228 (lane W), the breaker's pass on UX-2063 (`08c9cfbf4`); pre-existing at `3f39e7b10`, 2026-12-18 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py

## Motivation

jsgate preloaded, 4.4.1, fd 1 closed, MAKEFLAGS ` --jobserver-auth=fifo:/dev/stderr --jobserver-auth=fifo:{vault}`:
the first word resolves once fds 0-2 are filled, so the undo closes the fill again, and make's pool lands on fd 1.

```text
4.4.1 gated, fd 1 closed, dead /dev/stderr word then the live word:   peak 8, diagnostics read into the vault
base 3f39e7b10:                                                        the same
```

J1 and J2: the undo should fire only for the word make will use, the last one.

## Decomposition

surfaces: `stdio_free`, `gone_now_resolves` (`tools/jobserver/client/jsgate.c`)
input classes: a dead word before a live one; the dead word names fd 0, 1 or 2
guards: UX-2063's dead-last-word cells
track: bounded - the undo reads only the last word

## Required Fix

A dead word naming a filled stdio ahead of a live word keeps the fill: peak at most 4, the vault its seed.

## Out of Scope

- a dead last word: UX-2063.

## Acceptance Test

A cell in `test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py`: dead `/dev/stderr` then the live word, fd 1 closed, 4.4.1 gated, peak at most 4, vault seed back.

## Outcome (round 228, 2026-12-18) — 🟢 Done

**Premise:** held. Container, 4 cores, the staged 4.2.1, 4.3 and 4.4.1 shims.

### The gap, measured

```text
gated, a dead word naming a filled stdio ahead of the live word, top -j8 -Orecurse, two `+` sub-makes -j8, pool of 4
at 0eb6d7bb7: 7 of 12 cells (4.2.1, 4.3, 4.4.1 x stdout fd 1, stderr fd 2, /proc/self/fd/1 and /proc/self/cwd/x fds 1+2) peak 12
```

### After

UX-2063's last-word route: the undo reads only the word make opens, so a dead word ahead of the live one keeps the
fill. `test_a_dead_word_ahead_of_the_live_one_keeps_the_fill`: 12 passed, all peak <= 4, vault 3/3.

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| A1 | the first fifo word kept, not the last (UX-2063's A6) | 18, these 12 among them |

### Deviation from the Required Fix

None; closed by UX-2063's commit, which deletes the every-word undo.
