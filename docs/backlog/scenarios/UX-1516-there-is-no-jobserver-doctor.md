# UX-1516: there is no `bga jobserver doctor` that checks what the wrapper will check

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1512` | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** cli | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

Row 19 of the jobserver scenario doc (2026-12-01), taken by no round. When a pool does not
reach a tool, the reasons sit in the wrapper's trust checks (auth style, fd pair, FIFO type,
`MAKEFLAGS` dropped by a recipe) and nothing runs them on demand.

## Decomposition

surfaces: `bga` CLI; the wrapper's `bga_trusted` (or the helper from `UX-1512`)
guards: one case per refusal reason
gap: reuse, not a second copy of the checks
track: bounded

## Required Fix

`bga jobserver doctor` runs the same checks the client runs, inside the caller's environment,
and names the first that fails.

## Out of Scope

Fixing the environment it diagnoses.

## Acceptance Test

Each refusal (closed fd, regular file, unrelated pipe pair, missing auth) is named.
Mutation: let the doctor use its own copy of the checks and change one (red parity).

## Decision

## Outcome
