# UX-2296: a live relative auth word that names a stdio after make's chdir is filled into

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 228 (lane W), the breaker's pass 3 on UX-2063 (`ca78852a9`); pre-existing at `3f39e7b10`, 2026-12-18 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`top/js` a live FIFO, `sub/js` a link to /dev/stdout, `make -C sub`, MAKEFLAGS ` --jobserver-auth=fifo:js`, fd 1
closed, 4.4.1: the word resolves before the fill, so nothing undoes it, and make opens sub/js, the filled fd.

```text
fifo:js, -C sub, fd 1 closed:   plain (0, 0.02 s)   gated (0, 1.42 s CPU), at 3f39e7b10, 0eb6d7bb7 and ca78852a9
```

The absolute form `fifo:/proc/self/cwd/js` was closed by the magic-link walk of UX-2063's held branch (`bfb722356`); the
relative one needs make's cwd.

## Decomposition

surfaces: `stdio_free`, `auth_may_reach` (`tools/jobserver/client/jsgate.c`)
input classes: live relative words; `-C` in argv, MAKEFLAGS or GNUMAKEFLAGS
guards: the chdir cells of UX-2063's held branch (`bfb722356`)
track: judgement - any relative fifo word unsure for the fill, against the J1 it gives up

## Required Fix

The cell above runs gated as plain: rc equal, CPU < 0.5 s.

## Out of Scope

- the rest of the gated route: UX-2063's design.

## Acceptance Test

A cell: live `fifo:js` under `-C sub`.
