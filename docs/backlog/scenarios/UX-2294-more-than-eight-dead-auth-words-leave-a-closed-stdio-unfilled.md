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
guards: the gated cells of UX-2063's held branch (`bfb722356`)
track: bounded - keep only the last dead word, or no bound
note: on main (`3f39e7b10`) any dead word is unsure, so this cap exists only on UX-2063's held branch; close with UX-2063's design

## Required Fix

Nine or more dead words change nothing: no fill and no bound, make's pool lifted above 2 at its own open (UX-2063):
peak at most 4, the vault its seed.

## Out of Scope

- the undo's reading of which word make uses: `UX-2292`.

## Acceptance Test

A gated cell in `test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py` with nine dead words then the live word,
fds 0+2 closed (fd 2 alone takes only the read end), 4.4.1, each job starting with a line on stdout and stderr: peak
at most 4 and above 1, vault seed back.

## Outcome (round 233, 2026-12-19) — 🟢 Done

**Premise:** held — on b9c799cbc any dead word leaves jsgate unsure, nothing is filled, and with fds 0+2 closed
4.4.1's write end lands on fd 2: make's warnings are tokens. UX-2063 removed `g_gone`, the bound and the fill.

### The gap, measured

jsgate.c at b9c799cbc, this cell, `-p no:xdist --tb=line`:

```text
(0, 8, 8, b'k:4: t0 err ...)        rc 0, peak 8, ran 8, the vault holds make's `in.mk:4: t0 err` warnings
```

### After

```text
python3 -m pytest -n 3 -q tests/unit/test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py
384 passed in 145.32s (0:02:25)
```

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| (1b) | open/openat return unlifted | 1 failed: (0, 8, 8, b'k:4: t0 err ...), the base's numbers |

### Deviation from the Required Fix

The Acceptance Test closes fds 0+2, not fd 2 alone as filed: with fd 2 alone the read end takes it and (1b) stays green.
