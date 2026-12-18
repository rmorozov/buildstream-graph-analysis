# UX-2294: more than eight dead auth words leave a closed stdio unfilled

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 228 (lane W), the breaker's pass on UX-2063 (`08c9cfbf4`); pre-existing at `3f39e7b10`, 2026-12-18 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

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
guards: the gated cells of UX-2063's held branch (`bfb722356`)
track: bounded - keep only the last dead word, or no bound
note: on main (`3f39e7b10`) any dead word is unsure, so this cap exists only on UX-2063's held branch; close with UX-2063's design

## Required Fix

Nine or more dead words still fill: peak at most 4, the vault its seed.

## Out of Scope

- the undo's reading of which word make uses: `UX-2292`.

## Acceptance Test

A gated cell with nine dead words, fd 2 closed, 4.4.1: peak at most 4, vault seed back.
