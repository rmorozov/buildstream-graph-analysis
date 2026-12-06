# UX-1663: a twin sandbox's exit closes a live holder after a truncated decisions file

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's deep breaker on e685ac37 (`twin.py`, `twin2.py`, /mnt/project-files/steward-breaker-2026-12-04/brkc3/; harness seed 4235) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py` (`test_1663_*`)

## Motivation

`UX-1656` guarded `_expire_unclaimed` (`tools/jobserver/broker.py`) on `_decisions_at.restarts`, but not the
two other closers. When decisions.jsonl is truncated before the broker reads the primary sandbox's row, `_live['a.bst']`
lists only the twin's nonce; the twin's exit runs `_exit_once` -> `note_done` -> `_close_holders_of`, which writes
`closed cause=sandbox_exit tokens=2` for a client still running. `twin.py`: client alive True, close rows
`[('closed','sandbox_exit',2)]` on main and on e685ac37. `twin2.py` (pool 3): main mints 2 mid-run (vault 3, 2 held);
e685ac37 stays conserved but books the give-back at stop as `surplus 2` then `leaked 2`, a false mint accusation.
Harness seed 4235 reds on e685ac37 and on lane A's head fc97c9aab ("holder key ... is a live holder's").

The scoped breaker on 1c378c98 traced harness seeds 7362 and 10808 to the same cause one step on: the twin's exit
books the primary's live tokens `unclaimed`, the client gives them back, the primary's `.done` drains again, and
`_drain_proxy`'s `back = min(got, debt["undrained"])` ignores `unclaimed`, so the give-back is booked `surplus`
(7362: `unclaimed 3` then `SURPLUS 3`; 10808: `unclaimed 2` then `SURPLUS 1`; `twin3.py`, brkc4/). On main the same
path mints (10808: "_repay refunded 2 ... which lost 0").

## Decomposition

surfaces: `_expire_unclaimed`, `_exit_once`, `_exit_dead_shims`, `_drain_proxy`'s `unclaimed` in `tools/jobserver/broker.py`
guards: a decisions restart, then a twin sandbox's exit or a dead shim, with the primary's client alive
gap: the restart guard covers one closer of three
track: judgement — which identity a closer may trust after a restart

## Decision

The architect's, round 202, 2026-12-05, on main 973fd4d6 (prototype /tmp/claude-0/arch-1663/proto).

```text
Route:     after a decisions restart, or while an exit's missing tokens sit `unclaimed`, an element's last exit
           (`_exit_once`, `_exit_dead_shims` -> `note_done`) still drains its proxy but does not close its holds; they
           close when the refund commits as `sandbox_exit` (in `_expire_unclaimed`, or at `stop` after the restart).
           The audit skips the holds of an element whose close is waiting. A later drain retires `unclaimed` as
           `drain_back` only up to the tokens that element's holds released since the park (tail read once, before
           the first `os.read`); beyond that it is still `surplus`, so a mint stays a mint. `_repay` keeps each
           cause's debt until its write lands, booked per write as UX-1650 does.
Rejected:  a restart check in `_exit_once` skipping `note_done` until stop (seed 7362 reds `_check_drained`);
           `back = min(got, undrained + unclaimed)` with no release bound (seed 1271: a mint absorbed);
           trusting `_live` after a restart (today: twin.py closes a live client).
Files:     tools/jobserver/broker.py (note_done, _drain_proxy, _repay, _claim, _expire_unclaimed,
           _audit_wrapper_leaks, stop); tools/jobserver/audit.py (`_HolderTail`: released tokens per element, kept
           across `_state`/`_restore`); tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py.
Guard:     test_1663_a_twin_exit_after_a_decisions_restart_closes_no_live_holder (no close row, surplus 0),
           test_1663_a_give_back_of_unclaimed_tokens_is_no_surplus (twin3), test_1663_a_mint_inside_an_unclaimed_window_stays_surplus;
           harness seeds 7362, 10808, 1271, 4516 green (7362 and 10808 red on main).
Mutation:  drop `restarts` from the close deferral (twin.py closes the live client); drop the release bound (1271
           red); `back = min(got, undrained)` (twin2/3 surplus 2); pop the debt before the put (4516 red). The task
           file's mutation moves: the check lives in `note_done`'s deferral, not `_exit_once`.
Class:     product
Invariant: each token lent to a proxy is paid back exactly once (drain, claim, exit refund closing at its commit, or
           audit) and never closed while unpaid: vault + proxies + held + debt + unsent = pool + uncaught mints.
           Walk: tests/jobserver_harness.py with decisions-truncate, EIO and shutdown-interrupt faults.
Split:     one track with UX-1721; this commit first.
```

## Required Fix

No closer (`_expire_unclaimed`, `_exit_once`, `_exit_dead_shims`) closes a holder whose sandbox identity is unknown
after a decisions restart; the final row carries no surplus for a give-back from such a holder.

## Out of Scope

The decisions file's own integrity.

## Acceptance Test

`twin.py` and `twin2.py`: no close row for the live client, final row `surplus 0`. Harness seeds 4235, 7362 and 10808 green; `twin3.py` books no surplus.
Mutation: drop the restart check in `_exit_once` (red).

## Outcome (round 202, 2026-12-05) — 🟢 Done

**Premise:** held — after a decisions restart a twin's exit closed the live primary's holder, and a give-back of
`unclaimed` tokens was booked `surplus`.

### The gap, measured

```text
$ python3 -I -u twin.py <main 973fd4d6> <tmp>      # twin2/twin3 alike; copies of brkc3/, brkc4/
client alive: True | close rows for it: [('closed', 'sandbox_exit', 2)]
twin2 final: {'surplus': 2, 'outstanding': 0, 'debt': 0, 'lent': 0}  events: ... ('surplus', None, 2), ('leaked', None, 2)
twin3 mid-run, after the primary's marker: broker.surplus 2 debt {'a.bst': {'unclaimed': 2}} vault 1 proxy 0
$ python3 -m tests.jobserver_harness S S+1      # at main
4235: 0 red   7362: Violation: surplus 3 > the 0 clients minted   10808: Violation: surplus 1 > the 0 clients minted
1271: 0 red   4516: 0 red
```

At main 4235 is already green (it was red on e685ac37); 7362 and 10808 are the surplus face, `twin.py` the close.

### After

```text
twin.py:  client alive: True | close rows for it: []   tail outstanding: {(pid, '3012', ns): ('make', 2, 'a.bst')}
twin2.py: final: {'surplus': 0, 'outstanding': 0, 'debt': 0, 'lent': 0}  events: ... ('release', None, 2), ('repaid', 'drain_back', 2)
twin3.py: mid-run, after the primary's marker: broker.surplus 0 debt {} vault 3 proxy 0
$ python3 -m tests.jobserver_harness S S+1
0 red of 1 <- 4235
0 red of 1 <- 7362
0 red of 1 <- 10808
0 red of 1 <- 1271
0 red of 1 <- 4516
$ nice -n 10 python3 -m tests.jobserver_harness 0 2000      # main 973fd4d6: 0 red of 6000 (0 6000)
0 red of 2000
```

An exit with tokens `unclaimed`, or any exit after a decisions restart, drains but defers its close to the refund's
commit (`_expire_unclaimed`, or `stop`); the audit skips a deferred element. A drain reads every byte, then books
them: `undrained` first, as on main; past it, `unclaimed` only within the proxy's conservation - lent in, less the
acquire rows read before its first byte (each lands after its bytes), plus the release rows read after its last
(each lands before its bytes), less what was booked before (never a mint's bytes). The rest is surplus. After a tail
restart the counts are not the proxy's: no `unclaimed` credit (surplus, the safe side), and the tail's counts start
over with the file (the verifier's copied ledger: 2, not 4). An interrupt after the read books its bytes all the
same. `_repay` books per write through `_Owed`, its write under `_signals_held`.

### Mutations verified red and reverted (12)

| # | mutation | reddened (`-k 1663`, 21 tests) |
|---|---|---|
| A1 | drop `restarts` from `note_done`'s deferral | `..._closes_no_live_holder[twin.py, twin.py-ledger-copied]`: 2 failed |
| A2 | no room: the `unclaimed` credit is `got - back` | the mint shapes: 4 failed |
| A3 | the room ignores acquire rows | the mint shapes: 3 failed |
| A4 | the room ignores earlier drains | the mint shapes: 3 failed |
| A5 | `_drained` counts a mint's bytes (`+ got`) | `..._a_mint_inside_an_unclaimed_window_stays_surplus` (both orders): 2 failed |
| A6 | the room bounds `undrained` too | `..._closes_no_live_holder[twin.py]`: 1 failed; seed 1613 at UX-1721's head |
| A7 | an unknown room credits `unclaimed` | `..._a_give_back_after_a_tail_restart_is_surplus`: 1 failed |
| A8 | no `unclaimed` credit | twin2, twin3 (both orders), mint (both): 5 failed |
| A9 | `_repay`'s write without `_signals_held` | `..._a_sigint_inside_an_exit_refund_write_pays_once`: 1 failed |
| A10 | `_restart` keeps `acquired`/`released` | `..._a_ledger_copied_over_itself_counts_each_row_once`: 1 failed |
| A11 | `_repay` pops the debt before the put | `..._an_interrupt_inside_an_exit_refund_keeps_the_rest_owed`, walk 575: 2 failed |
| A12 | no `finally`: an interrupt after the read drops its bytes | `..._the_walks_that_found_it_are_green[415]`: 1 failed |

Seeds 415, 575, 1773 (this fold's first sweep: an interrupt at the tail read after the bytes; a mint's bytes counted
as drained) and 1613 (UX-1721's head: a release row erased unseen, under A6's bound) join the walk guard. The
verifier's `test_a2` and `test_a3` shapes are guards in both orders. Changed existing tests, each red under its own
row's mutation: `test_a_failed_read_at_a_sandbox_exit_closes_its_holders_on_the_next_read` (one tick before the EIO;
UX-1528's `_closed_tail` forgetting `_unclosed`: 1 failed), `test_an_unpaid_debt_never_reads_balanced` (its stub
takes the owner; UX-1462's unlanded debt dropped: 1 failed),
`test_1552_a_reused_pid_in_one_sandbox_reads_alike_in_the_tail_and_the_summary` (one more tick; UX-1552's close of
one hold of the group: 1 failed, 1 passed).

### Deviation from the Required Fix

The check lives in `note_done`'s deferral, not `_exit_once`; the room bounds the `unclaimed` credit, not `undrained`'s retirement (A6, seed 1613).

**Review** (Codex, PR #397, two P2s): a failed ledger refresh kept `_counts`' stale totals, so an unread acquire
row left the room 3 and a 3-byte mint retired `unclaimed` 3 (`surplus 0`): `_counts` is None when `holders.unread`
(an OSError, a seen ledger gone, a tail past `_TAIL_MAX`). An acquire row landing between the drain's two counts
did the same: the room subtracts the larger acquired count, held tokens never drained. Guards
`test_1663_a_mint_after_a_failed_ledger_read_stays_surplus`, `test_1663_an_acquire_landing_mid_drain_shrinks_the_room`;
each fix reverted: 1 failed, 23 passed / 1 failed, 24 passed (`-k 1663`).
