# UX-1844: an emptied MAKEFLAGS override hides the pool's auth from sub-makes

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 203's fourth breaker pass (`P2.mk`, `P3.mk`, scratch) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

A wrapped make given `MAKEFLAGS=-j3` (also `:=`, or `MAKEFLAGS=-k` with an option `-j3`) is rewritten to an empty
`MAKEFLAGS=` override; under a 4.4.1 `-j6` pool, `ceiling` mode, a `$(MAKE)` chain 2 or 3 deep peaks at 1, against
3 for `-j3` alone and for `MAKEFLAGS+=-j3`: the override hides `--jobserver-auth` from recipes, so each sub-make
runs serial. The user's own `MAKEFLAGS=-k` does the same in plain make. It narrows; nothing escapes.

## Decomposition

surfaces: `bga_make_mf`'s rewrite in `_common.sh`
guards: a 2- and 3-deep `$(MAKE)` chain under a pool, the width the `-j` ceiling
gap: the rewrite keeps the override's reset of the inherited flags
track: judgement — keep the user's override as theirs, or carry the auth through it

## Required Fix

A sub-make under a rewritten `MAKEFLAGS=` override joins the pool, at the ceiling the dropped `-j` named.

## Out of Scope

An override the user wrote with no `-j` (make's own behaviour).

## Acceptance Test

`P2.mk`/`P3.mk` under a 4.4.1 `-j6` pool, `ceiling`, `MAKEFLAGS=-j3`: peak 3. Mutation: the fix undone (red).
