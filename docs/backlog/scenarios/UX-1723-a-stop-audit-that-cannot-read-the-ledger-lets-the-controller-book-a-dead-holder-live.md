# UX-1723: a stop audit that cannot read the ledger lets the controller book a dead holder live

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the round-195 breaker, finding 2 (`brk/test_zz_brk_eio.py`, round-195 scratchpad; walk seed 12444) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_stop_audit_that_read_nothing_leaves_the_books_unknown.py`, `tests/unit/test_each_breaker_find_replays_under_the_harness.py`

## Motivation

`PoolController.stop` audits once more before its final row (`audit_leaks`, `UX-1462`). When that audit's ledger
open fails, it refunds nothing; `_write_final`'s own refresh then reads the killed holder's acquire as a live one,
`outstanding`, and vault + outstanding == pool reads balanced - with the dead holder's token lost from the vault.
Pre-existing, the breaker read: round 195 does not touch `controller.py`.

```text
# brk/test_zz_brk_eio.py: solo harness, ceiling 10; a client takes 1, writes its acquire, is killed;
# stop(fault=EIO at the first `open` in `refresh`); at track-b2
Violation: a controller final row says balanced, vault 8, pool 9
$ seedtrace.py <tree> 12444                    # the walk, at track-b2
12444 Violation a controller final row says balanced, vault 8, pool 9
```

## Decomposition

surfaces: `PoolController.stop` and `_write_final` in `tools/jobserver/controller.py`
guards: the breaker's schedule; a stop audit whose ledger read fails, then a final row that reads it
gap: the final row's refresh is not the audit's: a holder no audit judged reads as live
track: judgement — re-audit at the final row, or read the books unknown (`balanced: None`) when the stop audit read nothing

## Decision

The architect's, round 202, 2026-12-05, on main 973fd4d6 (prototypes /tmp/claude-0/arch-1665/tree, tree3).

```text
Route:     `_HolderTail.refresh` records `self.unread` on every return (inline, no helper: the harness keys fault sites
           on frame names); `PoolController.stop` copies it to `self._unaudited` after its `audit_leaks()`;
           `_write_final` writes the existing `_UNTAILED` row when `(holders is None or self._unaudited) and not
           self.broker_owns_audit`. controller.py: a class attribute, one line in `stop`, the condition.
Rejected:  re-audit at the final row (a second /proc scan and refunds in the final writer; fail-twice-then-succeed
           still splits the books); retrying the stop audit (same hole); booking on the audit's read with no final
           refresh (breaks UX-1643's count-before-tail order); reusing `_peer_unknown` (wrong meaning).
Files:     tools/jobserver/controller.py, tools/jobserver/audit.py, tests/unit/test_a_stop_audit_that_read_nothing_leaves_the_books_unknown.py,
           tests/unit/test_each_breaker_find_replays_under_the_harness.py (pin 12444), docs/design/jobserver-protocol.md
           (the `_UNTAILED` cause cell gains the stop audit's read). No new `unknown` string, no version move.
Guard:     the breaker's schedule (solo harness, ceiling 10, a client takes 1, writes its acquire, is killed; EIO at
           the first `open` in `refresh` during stop): `balanced None` with `_UNTAILED`; walk seed 12444 green
           (main 1 red of 1; seeds 12000-12600 main 1 red, route 0).
Mutation:  drop `or self._unaudited` from `_write_final`: 12444 red, "a controller final row says balanced, vault 8, pool 9".
Class:     product
Invariant: a controller final row reads True only on a ledger read its stop audit judged; EIO on each `open` in
           `refresh` is already injected by the walk; seed 12444 pinned.
Split:     readers track A, first; UX-1665 after it (same lines in `refresh`).
```

## Required Fix

A controller final row never reads balanced when the stop audit did not read the ledger it books: either the final
row's read is audited too, or the verdict is None with a reason.

## Out of Scope

The broker's final row (its own audit, `UX-1462`); a holder whose acquire row was erased (`UX-1643`).

## Acceptance Test

`brk/test_zz_brk_eio.py`'s schedule as a unit test: the controller final row reads balanced False or None with an
`unknown` reason, never True; walk seed 12444 green. Mutation: the stop audit's failed read ignored again (red).

## Outcome (round 202, 2026-12-05) — 🟢 Done

**Premise:** held — the stop audit's failed open refunds nothing and the final row's own read books the dead holder
live: vault 8 + outstanding 1 == pool 9 reads balanced.

### The gap, measured

```text
$ python3 -I plain.py <tree> 12444 12445          # the walk, seed 12444, at 973fd4d6
1 red of 1
12444 Violation: a controller final row says balanced, vault 8, pool 9
```

The breaker's schedule (solo, ceiling 10, a client takes 1, writes its acquire, is killed; EIO at the first `open`
in `_HolderTail.refresh` during stop) reads the same: the audit judged nobody, `_write_final`'s refresh read the
acquire, and the dead holder's token, lost from the vault, counted as held.

### After

```text
$ python3 -I plain.py <tree> 12444 12445
0 red of 1
$ pytest test_a_stop_audit_that_read_nothing_leaves_the_books_unknown.py \
    test_each_breaker_find_replays_under_the_harness.py::test_1723_walk_seed_12444_...
3 passed
```

`_HolderTail.refresh` records `unread` on every return; `stop` copies it after `audit_leaks()` to `_unaudited`;
`_write_final` writes the existing `_UNTAILED` row on it: `balanced None`, "the ledger could not be read at stop".
The same schedule with the audit's open unfaulted refunds the holder and reads `balanced True`; with the ledger
moved away for the audit's open alone (`FileNotFoundError` on a seen ledger), `_UNTAILED` again.

### Mutations verified red and reverted (4)

| # | mutation | reddened |
|---|---|---|
| A1 | `_write_final`: drop `or self._unaudited` | the EIO schedule and seed 12444, both "a controller final row says balanced, vault 8, pool 9"; 2 failed, 20 passed |
| A2 | `stop`: `self._unaudited = True` (every stop unaudited) | the unfaulted schedule, `[(None, ...)] == [(True, None)]`; 1 failed, 1 passed |
| A3 | `refresh`: drop the leading `self.unread = True` (an `OSError` return leaves it False) | the EIO schedule and seed 12444; 2 failed, 20 passed |
| A4 | `refresh`: `self.unread = self.seen` -> `False` (verifier: survived 202 tests) | the `[ENOENT]` schedule, "says balanced, vault 8, pool 9"; 1 failed, 2 passed |

### Deviation from the Required Fix

None: the second branch (`balanced None` with a reason), the architect's route; `_HolderTail.__init__` gains
`self.unread = False` beside it so a tail never refreshed has the attribute. The Invariant held is narrower than the
Decision's: a controller final row reads True only when its stop audit read the ledger. A holder that acquires and
dies after that read, before `_write_final` counts the vault, still reads True - `UX-1822`'s; the walk freezes the
world at shutdown (`step(world=False)`), so it cannot reach it and the harness is unchanged.
