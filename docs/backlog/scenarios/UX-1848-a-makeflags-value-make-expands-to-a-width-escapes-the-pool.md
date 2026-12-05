# UX-1848: a MAKEFLAGS value make expands to a width escapes the pool

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 203, UX-1847's measurement (steward's review of the fail-closed head) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`make 'MAKEFLAGS=-j$(N)' N=8` under a pool of 4 peaks 8 (make 4.4.1, 3/3), on main `b05a49b2` and on round 203's
head alike; `GNUMAKEFLAGS=-j$(N) N=8` and `MAKEFLAGS!=echo -j8` the same. The wrapper cannot read the value, so it
cannot drop its -j, and make reads the expansion's -j over the pool's auth and runs a pool of its own.

## Decomposition

surfaces: `bga_run_make`, `bga_make_mf` (`_common.sh`); `jobs_word` (`pool_escapes.py`)
guards: the three spellings × `$`, `\` and `!=` on 4.2.1/4.3/4.4.1, with and without an option's -j
gap: the width is known only to make, after its own expansion
track: judgement — e.g. a trailing `MAKEFLAGS+=` of the relay's auth make reads last, or `--eval` read-back

## Required Fix

An unread (GNU)MAKEFLAGS value never yields a make wider than the pool.

## Out of Scope

An option's -j beside it (`UX-1847`: make keeps its own -jN).

## Acceptance Test

The three spellings under a pool of 4 on each make: peak ≤ 4. Mutation: the fix undone (red).
