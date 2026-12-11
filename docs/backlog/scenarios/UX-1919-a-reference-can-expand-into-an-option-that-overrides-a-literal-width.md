# UX-1919: a reference can expand into an option that overrides a literal width

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** Codex r4817053729 on #392 (c4005670) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

Owner, 2026-12-11 (decision D7): left to `UX-1859`. If the value reading is deleted, this case no longer exists and the row closes with it.

`GNUMAKEFLAGS=-j8 $(X) X=-j1`: make 4.3 runs at -j1, the classifier reads 8 because substituting a digit for `$(X)`
leaves -j8 standing. It trades against brk392g A1 (`MAKEFLAGS+=-j8 $(E)` must name 8): an expansion the argv defines
can be read (`UX-1917`), one it does not cannot be told from an empty one.

## Decomposition

surfaces: `_folds_width` (`pool_escapes.py`)
guards: a reference after a literal -j, its value in the argv or not, on 4.4.1 and 4.3
gap: a reference is assumed never to expand into an option
track: judgement — the trade against A1

## Required Fix

A reference after a literal width is read expanded where the argv defines it; the owner decides the undefined case.

## Out of Scope

A width that needs make's version (`UX-1913`, `UX-1915`).

## Acceptance Test

Codex's argv reads 1 (or unknown); `+=-j8 $(E)` still reads 8. Mutation: the reference read as a word (red).
