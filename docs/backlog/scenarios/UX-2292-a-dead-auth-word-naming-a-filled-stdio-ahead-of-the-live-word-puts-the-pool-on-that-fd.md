# UX-2292: a dead auth word naming a filled stdio ahead of the live word puts the pool on that fd

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 228 (lane W), the breaker's pass on UX-2063 (`08c9cfbf4`); pre-existing at `3f39e7b10`, 2026-12-18 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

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

A dead word naming a filled stdio ahead of a live word keeps the fill: peak at most 4, the vault its seed.

## Out of Scope

- a dead last word: UX-2063.

## Acceptance Test

A cell in `test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py`: dead `/dev/stderr` then the live word, fd 1 closed, 4.4.1 gated, peak at most 4, vault seed back.

## Notes

- 2026-12-18 (round 228): UX-2063's last-word route closed this (`ca78852a9`) and breaker pass 3 reopened it: which
  word is make's last depends on getopt (`-o`, `-I`, `-W` swallow the next word) and make's first-word rule, so
  jsgate cannot know it without make's own parse. UX-2063 is held for a design round (decide at make's own `open()`), which
  is where this closes; main leaves these cells at peak 12. A fix needs make's real last word, e.g. read after its parse.
