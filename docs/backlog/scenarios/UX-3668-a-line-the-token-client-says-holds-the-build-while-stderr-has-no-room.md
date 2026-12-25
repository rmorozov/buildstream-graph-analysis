# UX-3668: a line the token client says holds the build while stderr has no room

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-1933 | **Found by:** round 313's breaker, 2026-12-25, pre-existing (`575cab9e8`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`UX-1933` made one line's write non-blocking. Every other line of `bga-token` still goes through `say()`, a plain write on fd 2 with the signals
blocked. A relay whose `release` row is refused, beside a stderr pipe nobody reads:

```text
stderr full    in anon_pipe_write past 4 s, TERM not heard
stderr empty   rc 1, "the release row was refused; 1 token left to the leak audit"
```

## Decomposition

surfaces: `token.c` `say()`, `write_now()`
inputs: a full pipe, terminal and socket; a line that must not be lost (a token's fate) and one that may
gap: a diagnostic decides whether the build runs on
track: judgement — which lines may be dropped, and how long the others may wait

## Required Fix

No line of the client holds a build for longer than a stated bound, and a token's fate is said wherever stderr takes it in that time.

## Out of Scope

The rc of a refused `release` row (`UX-3666`).

## Acceptance Test

Each `say()` site with a full stderr: the client ends within the bound, the vault whole. Mutation: the plain write (red).
