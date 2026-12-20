# UX-2296: a live relative auth word that names a stdio after make's chdir is filled into

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 228 (lane W), the breaker's pass 3 on UX-2063 (`ca78852a9`); pre-existing at `3f39e7b10`, 2026-12-18 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py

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

A gated 4.4.1 cell in `test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py`: live `fifo:js` at the top, `sub/js`
a link to /dev/stdout, `make -C sub`, fd 1 closed: rc 0, 8 jobs, CPU < 0.5 s, "cannot open jobserver" as plain.

## Outcome (round 233, 2026-12-19) — 🟢 Done

**Premise:** held — on b9c799cbc the relative word resolves at the constructor (cwd top), so the fill stands, make
opens sub/js after its chdir, reads the filled /dev/null as its pool and spins. UX-2063 removed the fill.

### The gap, measured

jsgate.c at b9c799cbc, this cell, `-p no:xdist --tb=line`:

```text
(0, 8, '2.90 s', 'in.mk:4: t0 err ...)        rc 0, 8 jobs, 2.90 s CPU, no "cannot open jobserver"
```

### After

```text
python3 -m pytest -n 3 -q tests/unit/test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py
386 passed in 147.16s (0:02:27)
```

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| (6) | restore the fd 1 fill | 1 failed: (0, 8, '2.90 s', ...), the base's numbers |

### Deviation from the Required Fix

None.
