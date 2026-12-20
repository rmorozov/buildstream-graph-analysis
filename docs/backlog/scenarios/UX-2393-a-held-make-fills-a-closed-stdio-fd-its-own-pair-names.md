# UX-2393: a held make fills a closed stdio fd its own pair names

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 233 (lane S), Codex on #436 (P2, 68f8e79f1) and two breaker passes on its fixes, 2026-12-19 (`laneS-round-233/attacks-codex.md`, `attacks-codex2.md`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`stdio_hold` (UX-2291) fills all but one closed stdio fd with wrong-way /dev/null so an ungated make 4.4's `fifo:`
write end lands above 2. When the make instead uses a pair whose write fd is one it filled, F_GETFD passes, make
takes tokens and cannot write them back.

```text
as --hold, MAKEFLAGS " -j --jobserver-auth=3,2", fds 1+2 closed, pipe on 3 holding +++:   plain (0, +++)  held (2, drained)
same under GNUMAKEFLAGS, or getopt spellings (--jobserver-a=, --jobserver-auth 3,2, ...):   plain (0, +++)  held (2, drained)
```

The gated route has the same class: jsgate's read-only fd 2 for 4.2/4.3 with fds 1+2 closed skips a fd only when
`stdio_named` reads a pair naming it, and an escaped `--jobserver\-auth=3,2` after a dead fifo word is not read (Codex
on d79414f13: 4.3 rc 0 with `+++` kept before, rc 2 drained after; not re-measured here).

Reached on the `as --hold` route (no -jN, SUBPOOL off/widen) below an unwrapped `-jN` make with fds 1+2 closed.

Two fixes were tried and reverted, each a new High (UX-1905: back to the architect):

| fix | the High it opened |
|---|---|
| any pair word in MAKEFLAGS/GNUMAKEFLAGS/argv keeps its fd closed (42e4e77e2) | a dead `x` or `1,2` ahead of the live fifo word: 4.4.1 peak 12, make's text in the vault; argv 4.2/4.3 rc -11 |
| only MAKEFLAGS' last word (8aacb6d8e) | argv `-j4` makes make ignore the pair: 4.4.1's write end on fd 2, 8 jobs under -j4; 4.2/4.3 -O with fd 2 closed rc -11 |

Whether make uses a pair depends on its own parse (argv -jN, getopt spellings, GNUMAKEFLAGS): the lane W lesson.

## Decomposition

surfaces: `stdio_hold` (`tools/jobserver/client/token.c`), `bga_make_exec` (`wrappers/_common.sh`), jsgate's fd-2 fill
and `stdio_named` (`tools/jobserver/client/jsgate.c`)
input classes: 4.2.1, 4.3, 4.4.1; pair last, dead word ahead, argv -jN, GNUMAKEFLAGS, getopt spellings; -O modes;
fds 1+2, 0+1+2 closed
guards: the stdio-closed walk's held cells; an unwrapped `-jN` top over a held sub-make
track: judgement - decide at make's own call (as jsgate's lift does), not by reading make's flags

## Required Fix

A held make with stdio closed returns every token it takes, keeps a 4.4 `fifo:` write end above fd 2, and does not
crash 4.2/4.3 under -O, whichever auth make actually uses.

## Out of Scope

- jsgate's lift at make's own open, pipe and dup: it fills nothing.

## Acceptance Test

`test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py`: the cells of both tables above, and an unwrapped
`-j4` top with fds 1+2 closed over a held `-Orecurse` sub-make, end as plain make with peak at most 4.
