# UX-1518: the pool's protocol is written only in code and tests

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** docs | **Area:** tools | **Shape:** mechanical | **Reading:** container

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

Review fixes (two verifiers' holds): the scanner now fails loudly, naming file:line, on a writer form it cannot
read as a string literal: `"event"` in a dict literal, `dict(event=...)` or `x["event"] = ...`; a `bga_ledger`
argument that is not a bare, `"x"` or `'x'` word; a controller action that is not a literal or a conditional of
literals. Shell writers are every file under `tools/native_trace/wrappers/` (`SHELL_WRITER_DIRS`), the
`bga_ledger()` definition skipped; actions are read only in `ACTION_METHODS` (`tick`, `_handle_overload`,
`_handle_underload`), so a string-first return elsewhere in `PoolController` is not counted. No real writer
tripped the loud failure. The page now says: `null` counts only on rows whose books were not read; the
controller's null row lacks `surplus`, `idle_token_s`, `vault_empty_s`, `sampled_s`; `_count_tokens` is one
`FIONREAD`, no retry, over `self.fd` and `global_fd` only; `leaked` fields by writer; a zombie is a gone
holder; the invariant's `X` term dropped (a refused `acquire` opens no holder, the wrapper writes the bytes
back); `--jobserver-auth` is `fd`, `fifo`, `auto`; shell `t` is `date +%s.%N` or 0. Fields stay unguarded.

| review mutation | reddened | count |
|---|---|---|
| `bga_ledger "probe"` / `'probe'` in `_common.sh` | first test, lists `['probe']` | 1 failed, 15 passed |
| `bga_ledger "$k"` / `bga_ledger $k` in `_common.sh` | the loud failure, `_common.sh:780`, and the derivation test | 2 failed, 14 passed |
| new `wrappers/zz_probe.sh` / `wrappers/flto/zz_probe` with `bga_ledger probe` | first test, lists `['probe']` | 1 failed, 15 passed |
| `return dict(event="probe", t=0)` in `pool.py` | first test, lists `['probe']` | 1 failed, 15 passed |
| `dict(event=kind)` / `{"event": kind}` (a parameter) in `pool.py` | the loud failure, `pool.py:1713` | 2 failed, 14 passed |
| `r["event"] = "probe"` in `pool.py` | first test, lists `['probe']` | 1 failed, 15 passed |
| `r["event"] = kind` in `pool.py` | the loud failure, `pool.py:1713` | 2 failed, 14 passed |
| `("probe" if self else "hold"), x` in `_handle_underload` | second test, lists `['probe']` | 1 failed, 15 passed |
| `action = "probe" if self.pool else "hold"` | second test, `['probe']` and `['withdraw_held']` | 2 failed, 14 passed |
| `action = self.pool` | the loud failure, `pool.py:846` | 2 failed, 14 passed |
| `return "probe", 1` in `_withdraw_over_width` (not a decider) | none, as designed | 16 passed |
| all reverted | none | 16 passed |

**Deviation:** the guard checks row kinds and controller actions, not fields; the Decision narrowed it to kinds, and the review made it fail loudly on writer forms it cannot read.
