# UX-3661: a relayed make splits a MAKEFLAGS value that spells a switch

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 313's breaker, 2026-12-25, pre-existing (`358db8101`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

A blank inside a MAKEFLAGS value is written `\ `. The wrapper splits there when it writes the relay's auth, so part of a value goes as a switch would.
`make -j4 --eval='X=ninja -j3'` whose recipe runs `$(MAKE) -j8`, make 4.4.1 (4.3 and 4.2.1 alike), rc 0:

```text
no pool   X=ninja -j3
relayed   X=ninja --jobserver-auth=fifo:/proc/self/fd/700
gated     X=ninja -j3
```

A newline in the value is lost too: `--eval=$'X=1 2\nX+=3'` reads `X=3` for `1 2 3`. The gate leaves MAKEFLAGS alone, so only a make it is not loaded in
is relayed so. `UX-1849` fixed the `-j1` path.

## Decomposition

surfaces: `bga_auth_word`, `bga_fifo_pair`, `bga_mf_split` and the auth loop of `bga_run_make` (`_common.sh`)
inputs: `\ -j3`, `\ --jobserver-auth=3,4`, `\ --\ `, a tab, a newline; each on 4.2.1, 4.3 and 4.4.1, relayed
gap: four readers split on every blank, one (`bga_word_starts`) on make's
track: mechanical — read each word's start through `bga_word_starts`

## Required Fix

A relayed make's MAKEFLAGS keeps every byte of every value.

## Out of Scope

The command line's own assignments (`UX-1841`, `UX-1845`).

## Acceptance Test

The values of `test_a_value_that_spells_a_switch_is_the_callers` below a `$(MAKE) -j8`, relayed: as written. Mutation: the split put back (red).
