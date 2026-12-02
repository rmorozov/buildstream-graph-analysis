# UX-1534: a vault-bound sandbox's holder key reused whole loses the dead holder's tokens

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1532` | **Found by:** the round-182 opus verifier of UX-1532 (probe P9; walk seed 94 merged with 24d9cc3ad) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py`

## Motivation

A holder is keyed `(pid, inv, pidns)`. A sandbox that binds the vault (no proxy) exits with a wrapper holding 2;
the next sandbox gets the same host pid (`inv`) and the same recycled pid-namespace inode, and its first wrapper the
same pid, so the key repeats. Its `acquire` overwrites the dead holder and its `release` closes the key: the 2
leave the books with no refund and no row. The broker's `final` row reads `balanced: false`, `vault 1`, `pool 3`,
`debt 0`, `outstanding 0`; the walk reaches it (seed 94 on a merge with 24d9cc3ad: "a controller final row names
0 of a 6 shortfall"). `UX-1532` keeps a reused *host* key's tokens owed and leaves sandbox keys out, because a
proxied sandbox's exit refund repays its own holders and a merge there refunds twice.

## Decomposition

surfaces: the holder key: `_HolderTail` in `tools/jobserver/pool.py`, the `acquire`/`release` rows of
`tools/native_trace/wrappers/_common.sh`, the protocol page's holder paragraph
guards: `test_1534_a_vault_bound_sandbox_key_reused_whole_loses_the_dead_holder` asserts the harness's
`Violation` today; it turns red once fixed and becomes the guard
gap: no part of the key survives a host pid and a namespace inode both recycled
track: bounded; the architect chooses the key from the Required Fix's starting point

## Required Fix

Key a holder by something reuse-proof. The architect's starting point: the process start time
(`/proc/<pid>/stat` field 22) written by the C helper (`UX-1512`) into the `acquire` row and repeated on
`release`, so `tools/jobserver/pool.py`'s `_HolderTail` keys `(pid, inv, pidns, start)` and the liveness test
compares the start time too. A protocol change: `docs/design/jobserver-protocol.md` bumps its version.

## Out of Scope

The host-key merge (`UX-1532`); a `leaked` row closing a later acquire (`UX-1533`).

## Acceptance Test

The schedule in `test_1534_...` (a.bst and b.bst bind the vault; b.bst's sandbox reuses a.bst's host pid and
namespace) refunds the dead holder's 2 and the broker's final row reads balanced; the test flips from expecting
the `Violation` to asserting vault 3. Mutation: drop the start time from the key (red).

## Outcome
