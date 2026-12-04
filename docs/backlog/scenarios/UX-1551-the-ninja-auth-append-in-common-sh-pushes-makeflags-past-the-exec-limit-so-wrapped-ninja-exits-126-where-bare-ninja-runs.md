# UX-1551: the ninja auth append in common.sh pushes MAKEFLAGS past the exec limit, so wrapped ninja exits 126 where bare ninja runs

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1513` | **Found by:** the round-184 `UX-1513` track (sonnet verifier, PASS, with this note) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the repro below is the reproduction, written as a test when the fix lands

## Motivation

`UX-1513`'s ninja append puts the auth last in `MAKEFLAGS`, so a long `MAKEFLAGS` runs past the exec limit. The repro
(`big.py` in the round-184 scratchpad, run from the repository root) varies the length and runs bare and wrapped ninja:

```text
130790 chars   bare 0      wrapped 0
131001 chars   bare 0      wrapped 126   exec: ninja: Argument list too long
```

Wrapped ninja exits 126 where bare ninja runs.

## Decomposition

surfaces: the ninja auth append in `_common.sh`
guards: a wrapped ninja at 131,001 characters of `MAKEFLAGS` exits 0
gap: the append has no length bound
track: judgement

## Required Fix

Bound the appended auth so `MAKEFLAGS` stays under the exec limit, or pass ninja's auth another way than `MAKEFLAGS`.

## Out of Scope

Ninja's own argument parsing; make, which reads the auth from `MAKEFLAGS` before the append.

## Acceptance Test

`big.py` at 131,001 characters exits 0 wrapped, as bare does. Mutation: restore the unbounded append, and wrapped exits 126
(red).

## Outcome
