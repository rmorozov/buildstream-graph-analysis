# UX-2294: more than eight dead auth words leave a closed stdio unfilled

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 228 (lane W), the breaker's pass on UX-2063 (`08c9cfbf4`); pre-existing at `3f39e7b10`, 2026-12-18 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py

## Motivation

jsgate keeps at most 8 dead `fifo:` words; a ninth reads as unsure, nothing is filled, and with fd 2 closed make's
pool lands on fd 2.

```text
4.4.1 gated, fd 2 closed, nine dead words then the live word:   peak 8, diagnostics read as tokens
```

J1 and J2. The bound is a fixed array; a MAKEFLAGS holds as many words as recursive makes add.

## Decomposition

surfaces: `clean_auth`, `g_gone` (`tools/jobserver/client/jsgate.c`)
input classes: 9+ dead words; fds 0, 1, 2 closed
guards: UX-2063's gated cells
track: bounded - keep only the last dead word, or no bound

## Required Fix

Nine or more dead words still fill: peak at most 4, the vault its seed.

## Out of Scope

- the undo's reading of which word make uses: `UX-2292`.

## Acceptance Test

A gated cell with nine dead words, fd 2 closed, 4.4.1: peak at most 4, vault seed back.

## Outcome (round 228, 2026-12-18) — 🟢 Done

**Premise:** held. Container, 4 cores, the staged 4.2.1, 4.3 and 4.4.1 shims.

### The gap, measured

The breaker (pass 1, `662c5c0f0`): nine dead words then the live word, 4.4.1 gated, fd 2 closed: peak 8,
diagnostics read as tokens; the cap was `g_gone[8]`.

### After

UX-2063's last-word route keeps one path, the last, and no list: `test_nine_dead_words_ahead_of_the_live_one_still_fill`
passes on 4.2.1, 4.3 and 4.4.1, peak <= 4, vault 3/3.

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| A1 | jsgate.c at `0eb6d7bb7` (the 8-word cap) | 2 of 3: 4.2.1 and 4.3 (4.4.1 held 4 in this cell; the breaker's peak 8 was its own cell) |

### Deviation from the Required Fix

None; closed by UX-2063's commit, which deletes the capped list.
