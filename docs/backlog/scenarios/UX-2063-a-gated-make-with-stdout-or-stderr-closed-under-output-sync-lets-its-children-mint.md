# UX-2063: a gated make with stdout or stderr closed, under output sync, lets its children mint

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-2059 | **Found by:** round 219 breaker design pass 4, 2026-12-13 (breakE/NOTES4.txt); round 219 breaker build pass 2 on 12aeea926, 2026-12-13: (a) a stale or unclean auth word ahead of ours, e.g. MAKEFLAGS ` --jobserver-auth=fifo:/tmp/gone-GMfifo1 --jobserver-auth=fifo:/proc/self/fd/700`, stops the fill; with fds 1-2 closed, 4.4.1 writes "make: *** ... Error 2" into its pool: tokens 35/3; (b) a make under `bga-token relay` (no preload) with fds 1-2 closed: 4.4.1 peak 12, tokens 35/3, on base too; both pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py

## Motivation

A gated make whose fd 1 or 2 is closed mints its own pool onto that fd; output sync (`-Orecurse`) replaces it in
each child, so the children's auth names a log pipe, is refused, and their `-j8` mints. Breaker `h2.py closefds=1`
(or 2) `oj="-j8 -Orecurse" k=2 plus=+ jobs=6 pool=4`, gate verified loaded: 4.3 peaks 12 on main and on lane E's
fix6, for fd 1 and fd 2; 4.2.1 peaks 12 with fd 1 closed. Controls peak 4: 4.4.1, stdio open, gateless, no `-O`.
UX-2059's design fills a closed fd 0 with /dev/null in a gated make (stdin closed: 9 -> 4); filling fds 1 and 2 was
rejected because a recipe's write to a closed stdout would then succeed (rc 0 where plain make gives rc 2).

## Decomposition

surfaces: jsgate.c's constructor (fd filler), the pool's placement in make
input classes: fd 0, 1, 2 closed, singly and together; `-O` none, line, target, recurse; make 4.2.1, 4.3, 4.4.1
guards: closed-stdio cells of the trust-rule walk, gate verified loaded
track: judgement - move make's pool off fds 0-2 without changing what a recipe's own stdio does

## Required Fix

A gated make's pool never lands on fds 0-2, on any route that mints it: the jsgate preload, a `bga-token relay` make
with no preload (Found by (b)), and an unsure auth word ahead of ours (Found by (a)); and a recipe writing to a closed
stdout or stderr still fails as with plain make.

## Out of Scope

- A sandbox with no /dev/null: declined, bst always provides one.

## Acceptance Test

The closed-fd-1 and closed-fd-2 cells under `-Orecurse` peak at 4 with the gate verified loaded on 4.2.1 and 4.3, and
a recipe `echo x` with stdout closed ends rc 2 as with plain make.

## Notes

- 2026-12-13 (round 219): UX-2059's fill (131689e68) closes the gated clean-auth cells: peak 12 -> 4, and 4.4.1 tokens
  35/3 -> 3/3, across all close sets and `-O` modes (guard:
  `test_a_gated_make_with_stdio_closed_keeps_its_pools_width`). Both cases in Found by remain; the row stays open.

## Decision (round 228, the architect after two breaker passes, UX-1905)

```text
Route:     the fill reads only the word make opens: the last fifo: word in make's order (GNUMAKEFLAGS, MAKEFLAGS,
           argv; `--` ends each, all strace-measured on 4.4.1); dead before the fill, it is undone when relative,
           alive after, or its openat2(RESOLVE_NO_MAGICLINKS) walk fails other than ENOENT/ENOTDIR
Rejected:  relative-last or -C rules: MAKEFLAGS carries -C, and fifo:/proc/self/cwd/js -C sub spins (1.42 s);
           -C chain emulation: make's env grammar plus symlinks, no end;
           O_PATH fill: fds 1+2 -Orecurse rc 1 vs plain rc 0 (4.2.1, 4.3, 4.4.1);
           chdir hook unfill: -C cell rc 1 vs plain 0 (make reads stdout's state at start, while filled)
Invariant: J1 peak<=pool and J2 vault==seed for any dead word that is not last; J3' make's open of its last word
           sees what plain make sees; an openat2 refusal (ENOSYS/EPERM) undoes the fill (J3' held, J1 lost)
Proof:     "can make's open reach a fill?" is answered by the kernel's walk of the last word under the filled fd
           table, in the constructor before main; only make's chdir changes the cwd (a magic link, so ELOOP covers it)
Amended:   breaker pass 3: which word is last is getopt's (`-o X`, the first-word rule), not jsgate's to guess. The
           undo walks EVERY absolute fifo: word in GNUMAKEFLAGS, MAKEFLAGS and argv (blanks end a path); the
           last-word reading stays only for a relative dead word. UX-2292 reopens: J1 lost there, J3' kept.
```

## Outcome (round 228, 2026-12-18) — 🟢 Done

**Premise:** held. Container, 4 cores, Python 3.13, gcc 13.3, the staged 4.2.1, 4.3 and 4.4.1 shims; base `3f39e7b10` (main after PR
349).

### The gap, measured

```text
# a top -j8 -Orecurse runs two `+` sub-makes -j8 of 6 jobs; fds 1, 2 or both closed; pool of 4
gated, dead first word `fifo:/tmp/gone-GMfifo1`:  4.2.1 fds 1|2|1+2 peak 12; 4.3 fds 1|2|1+2 peak 12; 4.4.1 fds 2 peak 12
relay alone (no preload):                          4.4.1 fds 1+2 peak 12, clean and dead first word
every other cell: peak <= 4; vault 3/3 in all
```

Gated: `stdio_free` read a `fifo:` path that resolves to nothing as unsure and filled nothing, so make's pool took
the closed fd. Relayed: make 4.4 open()s a `fifo:` auth onto its lowest free fd (strace: `2 -> pipe` read end, `3`
the write end, in the top make).

### After

```text
python -m pytest -q -n 2 tests/unit/test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py   61 passed in 47.99s
```

jsgate fills past any dead word. After the fill, any absolute `fifo:` word in GNUMAKEFLAGS, MAKEFLAGS or argv
whose `openat2(RESOLVE_NO_MAGICLINKS)` walk fails other than ENOENT/ENOTDIR (a magic link: `/dev/stdout`,
`/proc/self/cwd/x`), or a relative last word dead before the fill, undoes it, so make opens what plain make opens
however getopt splits its words. The relay is unchanged: 14 relayed 4.4.1 cells pin its `fifo:` offer. Shaped by
the architect after two breaker Highs (UX-1905), amended after pass 3; the Decision is above.

### Mutations verified red and reverted (9)

| # | mutation | reddened |
|---|---|---|
| A1 | the relay offers its pair when any of fds 0-2 is closed (the first answer here) | 7: every relayed plain-line cell |
| A2 | a dead path read as unsure again | 7: gated 4.2.1 and 4.3 every close set, 4.4.1 fds 1+2 |
| A3 | the undo dropped | 3: the dead-last-word cells (4.4.1 spins, 0.61 s CPU for 8 x 0.2 s jobs) |
| A4 | a relative fifo word unsure (the second answer here) | 7: the gated relative cells |
| A5 | `resolve` 0 in the openat2 walk | 11: the dead-last-word, chdir, order and split cells |
| A6 | jsgate.c at `ca78852a9` (the last word alone, the third answer) | 5: every split cell |
| A7 | the relative-last-word undo dropped | 2: the relative chdir cells |
| A8 | argv not scanned | 1: the argv-only split cell |
| A9 | MAKEFLAGS read before GNUMAKEFLAGS (pass 2) | 1, at `ca78852a9`; moot once every word is walked |

### Deviation from the Required Fix

The relay half is not fixed. The first answer (the relay hands a pair when a stdio is closed) fixed the `+`-line
-Orecurse fds 1+2 cell and regressed every plain-line cell with any stdio closed to peak 12 (breaker, base 4):
reverted, and the -Orecurse fds 1+2 cell filed as `UX-2291`. Relayed 4.2.1 and 4.3 with fds 1 and 2 both closed
segfault in make itself (rc 139, or OOM-killed at 137), plain `make -O` with no width too: `UX-2290`. The breaker's
second answer (a relative dead word unsure) fixed a `-C` spin and gave up the pool for every relative dead word ahead
of the live one (27 of 36 cells peak 9-12, breaker pass 2). The last-word route closed `UX-2294` (an 8-word cap) by
deleting its list; it closed `UX-2292` too until pass 3 showed the last word is getopt's, so `UX-2292` is open again.
Pass 3's two pre-existing cells are `UX-2295` and `UX-2296`. A relative dead last word gets no fill, as at base.
