# UX-1518: the pool's protocol is written only in code and tests

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** docs | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_protocol_names_every_row_kind.py`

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

Gap: before the page, `grep -rl 'acquire.*release.*leaked' docs/design/` printed nothing, and
`tests/unit/test_the_protocol_names_every_row_kind.py`'s derivation (AST over `tools/jobserver/*.py` and
`bwrap_shim.py`, `bga_ledger <kind>` in `_common.sh`) printed 16 event kinds and 4 controller actions
(`hold`, `add`, `withdraw`, `withdraw_held`), against the 7 the Motivation listed.

Close: `docs/design/jobserver-protocol.md`, version 1 (actors, the 4 actions, the 16 row kinds with writer,
file and fields, the three auth styles, the invariant, the five `unknown` texts); one link from
`architecture.md`. No code under `tools/` changed. `python3 -m pytest -q -p no:xdist
tests/unit/test_the_protocol_names_every_row_kind.py`: 4 passed in 0.33s. The writer list is one constant,
`WRITERS` (a glob for `tools/jobserver/*.py`, so `lifecycle.py` is read when it lands; `UX-1512` adds its
`token.c` there with a scanner for the suffix).

| mutation | reddened | count |
|---|---|---|
| `{"event": "probe"}` appended in `pool.py` only | `test_every_written_row_kind_is_in_the_protocol_and_the_reverse`, lists `['probe']` | 1 failed, 3 passed |
| `admission_release_refused` row dropped from the page | same, lists `['admission_release_refused']` | 1 failed, 3 passed |
| `bga_ledger probe` added in `_common.sh` only | same, lists `['probe']` | 1 failed, 3 passed |
| `action = "probe"` added in `PoolController` | `test_every_controller_action_is_in_the_protocol_and_the_reverse` | 1 failed, 3 passed |
| a `ghost` row on the page, no writer (the reverse) | same first test, lists `['ghost']` beside `['grant']` | 1 failed, 3 passed |
| a new `tools/jobserver/zz_probe.py` with `{"event": ...}` | same first test, lists `['lifecycle_probe']` | 1 failed, 3 passed |
| all reverted | none | 4 passed |
