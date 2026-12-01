# UX-1518: the pool's protocol is written only in code and tests

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** docs | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

Extraction needs a contract. The ledger row kinds (`acquire`, `release`, `leaked`, `closed`,
`drain`, `surplus`, `final`), the auth styles and the conservation invariant are defined only by
`pool.py`, `ledger.py`, `_common.sh` and their tests.

## Decomposition

surfaces: a new `docs/design/jobserver-protocol.md`; `tools/jobserver/ledger.py`
guards: every row kind the code writes is in the document, and the reverse
gap: versioning
track: bounded

## Required Fix

A versioned protocol document: actors, row kinds and fields, auth styles, the invariant and
what `unknown` means. A guard holds the row kinds in sync with the writers.

## Out of Scope

Changing the protocol.

## Acceptance Test

The guard lists both directions. Mutation: add a row kind to a writer only (red).

## Decision

## Outcome
