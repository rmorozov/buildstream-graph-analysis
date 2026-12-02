# UX-1518: the pool's protocol is written only in code and tests

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** docs | **Area:** tools | **Shape:** mechanical | **Reading:** container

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

Architect, 2026-12-02. Premise correction: the code writes 16 event kinds plus the controller's 4 actions, not the 7 the Motivation lists.

```text
Route:     docs/design/jobserver-protocol.md, version 1: actors, every row kind with writer, file and fields, auth styles
           (fifo:, R,W, --jobserver-fds), UX-1510's conservation invariant, what `unknown` means; the guard derives the
           written kinds from the writers (AST over tools/jobserver/*.py and bwrap_shim.py for dict literals with
           "event", PoolController's actions, `bga_ledger <kind>` in _common.sh) and compares both ways
Rejected:  a Python ROW_KINDS the writers import (shell and C cannot); generating the doc; a version on every row
Files:     docs/design/jobserver-protocol.md (new); tests/unit/test_the_protocol_names_every_row_kind.py (new);
           docs/design/architecture.md (one link)
Guard:     tests/unit/test_the_protocol_names_every_row_kind.py - written set == the doc's table, both directions listed
Mutation:  add {"event": "probe"} to a writer only; drop admission_release_refused from the doc; add `bga_ledger probe`
Class:     product (R4)
Invariant: none - a document
```

Estimate ~150 doc + 80 test lines, sonnet. UX-1512 adds token.c to this guard's writers.

## Outcome
