# UX-1859: the make wrapper stops rewriting (GNU)MAKEFLAGS values

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-1858 green | **Found by:** the below-make design, architect 2026-12-06 (`/mnt/project-files/below-make-enforcement/design.md` §6) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

Four breaker passes on round 203 found the wrapper's value parser wrong in a new place each time (architecture review
47). Once the gate covers what the wrapper caught, the value rewrite is a second mechanism for the same width, and
the positional class cannot occur without it.

## Decomposition

surfaces: `bga_make_mf` (`tools/jobserver/client/wrappers/_common.sh`), the value reading in `jobs_word`
(`tools/native_trace/pool_escapes.py`)
guards: the review's walk (I2) with no value rewritten; the gate off
gap: two mechanisms for one width
track: judgement

## Required Fix

Delete the value branch of `bga_make_mf` and the value reading in `jobs_word`. The wrapper keeps the argv relay and
bare `-j`. Retire the value cells in `test_the_classifier_reads_the_width_make_uses.py`; their survivor is
`UX-1857`'s walk.

## Out of Scope

The argv `-jN` relay and bare `-j`, which a make with no hook (static, `env -i`) still needs.

## Acceptance Test

The review's walk (I2) passes with no value rewritten, and peak <= pool comes from the gate. Mutation: turn the gate
off (the value cells peak at 8: red).
