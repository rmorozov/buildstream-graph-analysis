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
guards: the dead-last-word cells of UX-2063's held branch (`bfb722356`)
track: bounded - the undo reads only the last word

## Required Fix

A dead word naming a stdio ahead of a live word changes nothing: no fill, make's pool lifted above 2 at its own open
(UX-2063): peak at most 4, the vault its seed.

## Out of Scope

- a dead last word: UX-2063.

## Acceptance Test

A cell in `test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py`: dead `/dev/stderr` then the live word, fds 0+1
closed (fd 1 alone takes only the FIFO's read end, where make's writes fail), 4.4.1 gated, each job starting with a
line on stdout and stderr: peak at most 4 and above 1, vault seed back.

## Notes

- 2026-12-18 (round 228): UX-2063's last-word route closed this (`ca78852a9`) and breaker pass 3 reopened it: which
  word is make's last depends on getopt (`-o`, `-I`, `-W` swallow the next word) and make's first-word rule, so
  jsgate cannot know it without make's own parse. UX-2063 is held for a design round (decide at make's own `open()`), which
  is where this closes; main leaves these cells at peak 12. A fix needs make's real last word, e.g. read after its parse.

## Outcome (round 233, 2026-12-19) — 🟢 Done

**Premise:** filed from the breaker's pass on `08c9cfbf4`; not reproduced this round: the cell passes on b9c799cbc's
jsgate.c and on `08c9cfbf4`'s jsgate.c alone (blind verifier). It stands as a pin on the lift: only (1b) reddens it.
UX-2063 removed the surface: nothing reads a `fifo:` word to place a pool, and make's FIFO is lifted at its own call.

### The gap, measured

jsgate.c at b9c799cbc: the cell passes (`3 failed, 1 passed` over this cell and UX-2294..2296's; this one passed). The
mutation below is its gap: make 4.4.1 opens the live word's read end onto fd 0 and its write end onto fd 1.

### After

```text
python3 -m pytest -n 3 -q tests/unit/test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py
383 passed in 145.29s (0:02:25)
```

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| (1b) | open/openat return unlifted | 1 failed: rc 0, peak 8, ran 8, the vault holds make's `t0 out` lines |

With fd 1 alone closed (the Acceptance Test as filed) (1b) left the cell green: the read end takes fd 1 and make's
writes there fail EBADF. The cell closes fds 0+1.

### Deviation from the Required Fix

The Acceptance Test closes fds 0+1, not fd 1 alone as filed (above); the filed premise did not reproduce.
