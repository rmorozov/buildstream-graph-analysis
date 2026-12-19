# UX-2393: a held make fills a closed fd an abbreviated auth option names

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 233 (lane S), breaker pass on 42e4e77e2 (Codex fix on #436), pre-existing on 68f8e79f1, 2026-12-19 (`laneS-round-233/attacks-codex.md` #2) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`stdio_hold` leaves a closed fd closed when MAKEFLAGS' last `--jobserver-auth=`/`--jobserver-fds=` word names it as
a pair. make reads MAKEFLAGS through getopt_long, so an abbreviation, a separate argument or a backslash names the
same pair and `last_auth` reads none of them: fd 2 is filled read-only and make takes tokens it cannot give back.

```text
as --hold, MAKEFLAGS " -j <word>", fds 1+2 closed, pipe on 3 holding +++:     plain     before/after
--jobserver-a=3,2, --jobserver-au=3,2, --jobserver-auth 3,2, --jobserver\-auth=3,2   (0, +++)  (2, drained)
--jobserver-f=3,2, --jobserver-fds 3,2 (4.3, 4.4.1)                                  (0, +++)  (2, drained)
--jobserver-auth=3,2                                                                 (0, +++)  (0, +++)
```

## Decomposition

surfaces: `stdio_hold`, `last_auth` (`tools/jobserver/client/token.c`)
input classes: 4.2.1, 4.3, 4.4.1; the six spellings above; fds 1+2 closed
guards: `test_a_held_make_leaves_a_closed_fd_its_pair_names_closed` per spelling
track: judgement - reading make's getopt spellings is the parse lane W learned not to guess

## Required Fix

No held make with fds 1+2 closed takes a token it cannot return under any spelling make 4.2.1-4.4.1 accepts for its
auth option, while a `fifo:` last word still gets the hold.

## Out of Scope

- The gated route: jsgate's lift does not fill.

## Acceptance Test

`test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py`: the held-make cell over the six spellings ends rc 0 with
the pipe's `+++` back on every version that accepts the spelling.
