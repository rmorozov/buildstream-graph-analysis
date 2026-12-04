# UX-1632: a command-line MAKEFLAGS assignment carries a width the wrapper does not read

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1563` | **Found by:** verifier on UX-1563, 2026-12-04 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

make 4.4.1 reads a command-line variable assignment `MAKEFLAGS=-j8` (and `MAKEFLAGS+=-j8`) as its own width, 8.
`bga_make_scan` (`tools/jobserver/client/wrappers/_common.sh`, `bga_make_walk`) reads only options, so the word
passes as a non-option, nothing is relayed, and make runs its own eight beside the pool. Pre-existing: the scan never
read a variable assignment.

```text
verifier on UX-1563 (its scratch test_escape_probe.py), make 4.4.1:
MAKEFLAGS=-j8 / MAKEFLAGS+=-j8 on make's command line -> make's width 8, the wrapper's none
under the pool -> peak 11
```

## Decomposition

surfaces: `bga_make_walk`/`bga_make_word` and `bga_make_refs` in `tools/jobserver/client/wrappers/_common.sh`;
`pool_escapes.jobs_word` in `tools/native_trace/pool_escapes.py`
guards: none yet
gap: no row in `tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py` spells a width as a variable
track: judgement (how make merges a command-line `MAKEFLAGS` with the environment's and the option words, and whether
the wrapper rewrites the assignment or relays and drops its `-j`)

## Required Fix

A width make 4.4.1 reads from a command-line `MAKEFLAGS=` or `MAKEFLAGS+=` assignment is read by the wrapper and
`jobs_word` alike and relayed as a ceiling, as an option-word width is.

## Out of Scope

A width set inside a makefile (`MAKEFLAGS += -j8`), which no argv shows; option spellings (`UX-1563`).

## Acceptance Test

`make MAKEFLAGS=-j8 all` and `make MAKEFLAGS+=-j8 all` under a FIFO pool of 4 peak at most 8 with one relay row each,
read in `tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py`. Mutation: the assignment branch dropped
(red).

## Outcome
