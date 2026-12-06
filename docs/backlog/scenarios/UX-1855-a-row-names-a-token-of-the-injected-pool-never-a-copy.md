# UX-1855: a row names a token of the injected pool, never a copy

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** the researcher's S1 reproduction | **Found by:** the below-make design, architect 2026-12-06 (`/mnt/project-files/below-make-enforcement/design.md` §6) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

Suspect S1, by reading (design §3): a wrapped tool under any pool a make minted trusts that pipe or FIFO
(`token_check`) and writes `acquire` rows for bytes that are not pool tokens. Killed, the audit refunds those bytes
into the vault, which mints tokens. The wrapper relay avoids it only by clearing the ledger variables for its
subtree; the gate cannot clear the environment of make's children.

## Decomposition

surfaces: `tools/jobserver/client/token.c` (`run`, `relay`, `dtlto`), `tools/native_trace/bwrap_shim.py`, the protocol
page
guards: S1's repro (a 4.3 `MAKEFLAGS += -j8` element whose recipe runs the `ld.lld` wrapper, SIGKILLed holding
tokens); a wrapped tool directly under the injected pool
gap: rows are written for any trusted auth, not for the injected pool's
track: judgement (opus, systems)

## Required Fix

The shim exports `BST_TRACE_JOBSERVER_POOL=<dev:ino>` of the auth it injects. `run`, `relay` and `dtlto` write ledger
rows only when their auth resolves to that pool. Any other pool is copies: no rows and no refund.

## Out of Scope

A pool the gate attached (`UX-1854`), which this row makes safe to feed.

## Acceptance Test

`tests/unit/test_a_row_names_a_token_of_the_injected_pool.py`: S1's repro, with the broker's `final` `surplus` at 0
and `balanced` true; a wrapped tool directly under the injected pool still writes its rows. Mutation: compare against
the auth's spelling instead of dev:ino (the copy rows return, surplus > 0: red).
