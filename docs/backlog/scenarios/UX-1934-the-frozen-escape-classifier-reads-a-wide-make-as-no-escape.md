# UX-1934: the frozen escape classifier reads a seven-digit make width as no escape, and no twin fixture notices

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 208's UX-1850 verifier (N1) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`tests/pool_escapes_frozen.py` (UX-1565's mirror) has no RELAY_MAX clamp and no mod-2^32 read: `make -j1000000`,
`-j4294967295`, `-j-5` read None (live 999999), `--jobs=4294967298` None (live 2). The twin test
(`test_the_escape_reader_folds_finished_subtrees.py`) has no width of six digits or more, so the divergence is
invisible. The clamp is UX-1850's; the mod-2^32 divergence predates it.

## Decomposition

surfaces: `tests/pool_escapes_frozen.py`, the twin test's fixtures
guards: a twin fixture at -j1000000 with the known divergence allowed and named
gap: the mirror and the live reader disagree where no fixture looks
track: judgement — update the mirror or name the divergence in the twin

## Required Fix

A wide-width fixture runs through both readers, and any divergence is named, not silent.

## Out of Scope

Changing the live reader.

## Acceptance Test

The twin at -j1000000 and -j4294967298. Mutation: the live clamp removed (red).
