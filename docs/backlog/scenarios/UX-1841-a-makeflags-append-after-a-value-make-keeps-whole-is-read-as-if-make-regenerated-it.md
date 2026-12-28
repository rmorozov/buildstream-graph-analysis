# UX-1841: a MAKEFLAGS append after a value make keeps whole is read as if make regenerated it

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 203's breaker on its own fix (`truth.sh`, scratch) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-1848; the guard is that row's

## Motivation

`MAKEFLAGS=-- k MAKEFLAGS+=-j3` (also `MAKEFLAGS=--`, `-k --`, `x --` before the append): make 4.4.1 runs with no
`-j` (no "forced" line, MAKEFLAGS `[-- k -j3]`), while `bga_make_scan` and `pool_escapes.jobs_word` both read 3.
`MAKEFLAGS=-j2 -- k` and `-k -- k` before the same append do give 3: make drops the `--` only when it regenerates
the value. The over-read can widen too: `\nGNUMAKEFLAGS\t=s -j3` ` \tMAKEFLAGS \v:::=-- -j5` `MAKEFLAGS+=n -j6` runs make at
3 while both readers relay 6; the pool's own tokens still bound it.

## Decomposition

surfaces: `bga_make_mf` (`_common.sh`), `jobs_word` (`pool_escapes.py`)
guards: the `+=` rows above against make 4.4.1, both readers agreeing
gap: which first values make regenerates is unmeasured
track: judgement — measure the rule first, then port it to both readers

## Required Fix

For a MAKEFLAGS `+=` after a value holding `--`, both readers give the width make 4.4.1 runs with.

## Out of Scope

GNUMAKEFLAGS' `+=`, which reads past `--` (UX-1710).

## Acceptance Test

`ASSIGNED` rows for the five first values above, each `("", ...)` or `("3", ...)` as make runs. Mutation: the
current `--` reset restored (red).

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-1848`](UX-1848-a-makeflags-value-make-expands-to-a-width-escapes-the-pool.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): bga_make_scan and preflight_word on 'MAKEFLAGS=-- k' 'MAKEFLAGS+=-j3' read 3; plain make runs 1. jobs_word now reads ''. Under the pool the peak is 4 either way.

```text
1841a [3]
1841b [3]
jobs_word='' preflight='3'
1841 nowrap nopool 4.4.1 peak=1 (4.3 peak=1)
1841 4.4.1 gate=1 peak=4; gate=0 relay peak=4
```
