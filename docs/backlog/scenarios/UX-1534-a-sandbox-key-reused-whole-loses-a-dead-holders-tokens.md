# UX-1534: a vault-bound sandbox's holder key reused whole loses the dead holder's tokens

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1532` | **Found by:** the round-182 opus verifier of UX-1532 (probe P9; walk seed 94 merged with 24d9cc3ad) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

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

## Outcome (round 185, 2026-12-04) — 🟢 Done

**Premise:** held — a vault-bound sandbox's reused `(pid, inv, pidns)` closed the dead holder's 2 with no refund.

### The gap, measured

```text
# at f1796f88f (UX-1533), the pin with its `pytest.raises` dropped
$ python3 -m pytest -n 1 -q tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py -k test_1534
E   tests.jobserver_harness.Violation: a broker final row names 0 of a 2 shortfall; ...
```

### After

```text
$ python3 -m pytest -n 2 -q tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py
97 passed in 3.21s
$ python3 -m tests.jobserver_harness 0 3000
0 red of 3000
# track B's two UX-1544 replays (5884e6eb3), copied untracked with `.key[:3]` and the pins flipped
$ python3 -m pytest -n 1 -q tests/unit/test_a_dead_vault_holders_key_reused_by_the_next_sandbox_leaves_the_books.py
2 passed in 0.72s
```

`_common.sh` reads `/proc/$$/stat` field 22 with builtins and exports it as `BGA_TOKEN_START`; `token.c`,
exec'd in that pid, writes it as `start` on every row (8 lines: a getenv, a digits check, the field).
`audit._row_key` and `ledger._holder_key` key `(pid, inv, pidns, start)`, or the old three without one;
`_holder_fields` repeats it on `leaked` and `closed`; `_gone_holders` also judges a host holder gone when its
pid answers with another start (`_restarted`). The pin is now
`test_a_vault_bound_sandbox_key_reused_whole_keeps_the_dead_holder_owed`: vault 3, final row balanced. The
harness client writes its start (`stamped`, on by default; the walk's odd seeds write none, as a helper with no
`/proc`); the UX-1532/1533 schedules run `stamped=False`, the reuse they pin being a start-less row's. Protocol
version 5; `BGA_TOKEN_START` has its row in `docs/guides/cli.md`.

### Mutations verified red and reverted (5)

| # | mutation | reddened |
|---|---|---|
| A1 | no client writes a start (`self.stamped = False`) | the pin, the live-pid test, both UX-1544 replays; 4 failed, 94 passed |
| A2 | liveness ignores the start (`_restarted` returns False) | `test_a_dead_host_holders_pid_held_by_a_live_process_is_refunded`; 1 failed, 96 passed |
| A3 | `ledger._holder_key` drops the start | `test_a_reused_pids_release_closes_its_own_hold_in_both_readers`; 1 failed, 96 passed |
| A4 | `_common.sh` sets no start of its own (the inherited `1` stays) | `test_the_real_helper_writes_its_own_start_time_on_both_rows`; 1 failed, 96 passed |
| A5 | `token.c` writes no start | the same test, `KeyError: 'start'`; 1 failed, 96 passed |

Rejected: dropping the start in `audit._row_key` alone reddens 30 (the harness's key disagrees with the
reader's: "a key no client wrote"), which is not the claim; A1 drops it on both sides.

### Deviation from the Required Fix

The start is read by `_common.sh`, not by `token.c`: a `/proc/self/stat` read in the helper is a `read other`
the relay's SIGKILL-window test (`test_a_makes_own_width_is_a_ceiling_inside_the_pool.py`) counts as a step.
A sandbox holder's liveness still reads the namespace scan, which carries no start.

```text
$ make lint
1199 files already formatted
```
