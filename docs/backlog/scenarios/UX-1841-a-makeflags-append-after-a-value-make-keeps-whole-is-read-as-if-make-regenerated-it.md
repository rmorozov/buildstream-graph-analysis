# UX-1841: a MAKEFLAGS append after a value make keeps whole is read as if make regenerated it

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 203's breaker on its own fix (`truth.sh`, scratch) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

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
