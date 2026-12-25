# UX-1848: a MAKEFLAGS value make expands to a width escapes the pool

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 203, UX-1847's measurement (steward's review of the fail-closed head); the steward's breaker pass 4 on 03327d6b (a sub-make's depth) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`make 'MAKEFLAGS=-j$(N)' N=8` under a pool of 4 peaks 8 (make 4.4.1, 3/3), on main `b05a49b2` and on round 203's
head alike; `GNUMAKEFLAGS=-j$(N) N=8` and `MAKEFLAGS!=echo -j8` the same. The wrapper cannot read the value, so it
cannot drop its -j, and make reads the expansion's -j over the pool's auth and runs a pool of its own. An option's
`-j3` beside it does not help, because relayed at 3, make still reads 8 (main 8 too; UX-1847). An unread name is the
same shape: with `-j3 'MAKE$(E)FLAGS=-j8'`, the relay's make expands the name and resets to 8 (breaker pass 3, M1;
main the same). Depth: `make 'GNUMAKEFLAGS=$(J)'` whose recipe runs `J=-j8 $(MAKE)` in a subdirectory resets the
sub-make to 8 (2/2, 4.4.1 and 4.3, head and main): the assignment reaches it in MAKEFLAGS past `--`, not in its argv.

**Priority, 2026-12-25:** High until the gate; Ruslan lowered it to Medium. `jsgate.so` feeds the pool such a make mints (`UX-1854`), so this is left
where the gate does not load: a static make, or a musl or older glibc sandbox (`UX-2045`).

## Decomposition

surfaces: `bga_run_make`, `bga_make_mf` (`_common.sh`); `jobs_word` (`pool_escapes.py`)
guards: the three spellings × `$`, `\` and `!=` on 4.2.1/4.3/4.4.1, with and without an option's -j
gap: the width is known only to make, after its own expansion
track: judgement — e.g. a trailing `MAKEFLAGS+=` of the relay's auth make reads last, or `--eval` read-back

## Required Fix

An unread (GNU)MAKEFLAGS value never yields a make wider than the pool.

## Out of Scope

A literal -j in an unread `=` value (`-k$(E) -j8`): main reads it and relays.

## Acceptance Test

The three spellings under a pool of 4 on each make: peak ≤ 4. Mutation: the fix undone (red).
