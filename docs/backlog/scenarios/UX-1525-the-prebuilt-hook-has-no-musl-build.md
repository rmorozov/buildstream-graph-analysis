# UX-1525: the prebuilt hook has no musl build, so an Alpine or musl host cannot load it

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1521` | **Found by:** UX-1521's track B, deferred in round 182 (the brief named no verifier or breaker) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

`UX-1521` built the prebuilt hook against glibc 2.34 and carries its label in `prebuilt.py`. A musl
host (Alpine) cannot load a glibc hook, so a portable bundle still has no capture path there.
Track B, the musl build, was split out of `UX-1521` in round 182 (its Outcome, last line).

## Decomposition

surfaces: the prebuilt hook's build script and `prebuilt.py`'s label table; the `bst-examples` job's image
guards: a musl-built hook loads and records a wrapper row on an Alpine image
gap: no musl toolchain in the build image; `UX-1521` measured glibc only
track: bounded

## Required Fix

Build the hook for musl, label it as such in `prebuilt.py`, and load it on an Alpine image in CI.

## Out of Scope

The glibc manylinux2014 build and its loads (`UX-1521`).

## Acceptance Test

On an Alpine runner the musl hook loads, and a capture under it records one wrapper row. Mutation: drop the
musl artifact from the build (red); label it glibc (red).

## Decision

None yet; the architect shapes the row when it is picked.
