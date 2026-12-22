# UX-1831: one failed ledger read books a real give-back as surplus

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1663` | **Found by:** round 202's breaker on the UX-1663 review fix (`f3287b737`, Codex P2 on PR 397) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_an_unread_ledger_decides_no_byte.py`

## Motivation

`f3287b737` makes `_counts` unknown when a refresh reads no ledger, so a mint after a failed read stays surplus. The
cost is the other side: one EIO on the drain's `took` or `gave` open books a real repayment of 2 `unclaimed` tokens
as surplus 2. The final row then reads surplus 2 and a `leaked` 2, and the pool runs 2 short until stop (twin3 setup,
fault on open 1 or 2: vault 1, surplus 2; no fault: vault 3, surplus 0). A drain while the tail is past `_TAIL_MAX`
does the same (reproduced only with `_TAIL_MAX` scaled to 520 B). The pool never runs over: the error is on the safe side.

The seeded walk is blind to it: 0 red in 10200 default seeds (0-200, 2000-12000); with REAP_P 0.9, REUSE_P 1.0,
TORN_P 0.3 it reds once in 1000 (seed 286, `surplus 2 > the 1 clients minted`, an EIO on the drain's first `refresh`
open; steward's breaker on PR 397, `/mnt/project-files/steward-breaker-2026-12-04/brk397/variant_sweep.py`). The guard
must be a scripted repro, not a seed.

## Decomposition

surfaces: `_drain_proxy` and `_book_drain` in `tools/jobserver/broker.py`
guards: one EIO on `took`, one on `gave`, a tail past `_TAIL_MAX`, a mint after a failed read (`f3287b737`'s guard)
gap: an unknown count decides at once instead of waiting for a good read
track: judgement

## Required Fix

A drain whose counts are unknown holds its bytes undecided and books them at the next good read; a mint stays surplus.

## Out of Scope

A mint while tokens are owed `undrained` (`UX-1823`).

## Acceptance Test

Repros under `/mnt/project-files/round-202-filings/ux1831/` read surplus 0, vault 3 under each fault; `f3287b737`'s
guard stays green. Mutation: book an unknown drain at once again (red).

## Decision

The session's, 2026-12-22, on main b3d24cb11 (lane J: UX-1831, UX-2083, UX-2043; prototype measured, then built).

```text
Route:     A drain whose counts were not read (`_HolderTail.unread`, never a restart) parks the bytes that need them:
           `unclaimed` tokens move to a debt cause `undecided`, one per byte in hand, never repaid as such. `_settle`
           drains that proxy again each tick and `_book_drain` books them on the first good read: within the proxy's
           room `drain_back`, past it `surplus` and the token back to `unclaimed`. Bytes past `unclaimed` are surplus
           at once: no count could place them. A claim reads once more before it lends; stop drains once more, then
           books what is still unread as surplus. Nothing is paid behind an unread ledger, nor while a byte is
           undecided: `_expire` reads first, and pays only if the proxy's rows are those the last drain looked at and
           counted; on a busy proxy only a holder whose own row and death are both read is paid (UX-2083's audit).
Rejected:  - leaving the bytes in the proxy when the first count fails: the second can fail after they are read;
           - writing them back: a live client reads them again, and a mint is laundered;
           - booking against the last good counts: `f3287b737`'s mint reads as a repayment.
Files:     tools/jobserver/broker.py (`_drain_proxy`, `_book_drain`, `_settle`, `_claim`, `_expire`, `stop`);
           tests/unit/test_an_unread_ledger_decides_no_byte.py; tests/jobserver_harness.py
Size:      90
Guard:     the twin give-back with an EIO on `took`, on `gave`, on both, and a tail past `_TAIL_MAX`: surplus 0, vault 3;
           a mint after a failed read, then a good one: surplus, whichever drain reads it; an unread exit pays nothing.
Mutation:  an unread drain booked at once (red); a parked byte booked home whatever the room (red); an unread exit
           paid at once (red).
Class:     product (R4)
Invariant: vault + proxies + held + debt = pool + mints not yet named, at every step; an exit token goes home once: for
           its byte, or for its holder's death, never both, and never while a process a row names holds it. A byte is
           surplus only when a good read of the ledger leaves it no room, or at a stop that never had one.
           Walk: tests/jobserver_harness.py, its EIOs on both counts.
Proof:     "Was this byte released or minted?" - the ledger's rows for this FIFO, read whole: room = lent in + released -
           acquired - drained, a token paid with no row counted drained. A release row lands before its bytes
           (`token.c`), so a good read after the byte has it; a later good read has it too, and an acquire landed since
           took a byte that was not drained.
Split:     one track, one file.
Question:  none
```

## Attacks

Breaker design pass on the lane's prototype (opus, 2026-12-22), on ee0f77e61 plus the uncommitted prototype; pool 4. Its
scripts: `/mnt/project-files/laneJ-round-254/breaker-1/`, run there as `python3 SCRIPT TREE CASE`. The answers are the
session's, each repro re-run on the built head.

### Pass 1 (UX-1904 design pass, 2026-12-22)

**new Highs: 2**

1. **High · ordering · new** - a token no row names is paid at the exit, a client then mints 1 beside a live holder:
   `room` never closed, so the mint repaid the holder's token and was never named (`att3.py rowless`: 5/4, surplus 0).
   Answer: the room the last look left past the live holders is closed by the payment (`_spare`, `_pay_gone`).
2. **High · failed-write · new** - `_expire` read `unclaimed` 0 as settled while `undecided` was not (`att.py mint_eio`,
   `mint_eio_nodec`: 5/4, surplus 2 for 1 mint). Answer: nothing expires while a byte is undecided.
3. **Medium · failed-write · new** - bytes parked by one EIO waited for the next sandbox's exit (`att2.py parked_claim`:
   0 of 4 usable for 50 polls). Answer: the claim drains and reads once more before it lends; only a ledger unread then
   too leaves them parked.
4. **Medium · failed-write · new** - a claim dropped `_held` while a close was pending, and the live hold closed
   (`att2.py unclosed_claim`). Answer: a claim keeps `_held`; the next drain rewrites it.
5. **Medium · failed-write · new** - a relay whose `release` row the disk refused exits clean and its token waits for the
   sandbox (`relay_refused.py enospc`: 3/4). Accepted, UX-2043's residual: no row tells it from a killed relay whose
   copies run on.
6. **Medium · failed-write · pre-existing** - an exit paid behind a ledger it could not read (`att.py unread_nodec`,
   `unread4`: 5/4). Answer: a payment needs a good read, and the proxy's rows as the last look saw them.
7. **Medium · ordering · pre-existing** - a holder between its release row and its byte at the first look was paid
   (`att.py stopped_first`, `stopped_claim`, `att3.py paid_twice`: 5/4). Answer: `_HolderTail.let_go`.
8. **Medium · ordering · new** - a holder that gave everything back and lives hid a dead one (`att2.py dead_behind`: 5/6).
   Answer: what released holders may still be writing is capped by the proxy's room.
9. **Low · identity · pre-existing** - one pid, two proxies, the older token given back first (`att.py two_wrong`).
10. **Low · failed-write · new** - an EIO over both of stop's drains, gone by the final read (`att.py stop_eio6`).
11. **Low · scale · new** - 400 held elements re-drained took 0.159 s a tick. Answer: a proxy is re-drained when it has
    bytes, a holder died, or a look is out of date: 0.010 s.
12. **Low · signal · pre-existing** - an interrupt inside `_move` at stop drops a token (`att2.py int_stop`, 7 of 134 lines).

Suspects: under `--diagnose` the shim forks bwrap, so `inv` is bwrap's parent; an acquire row landing after its token's
payment (`att2.py late_row`, `waiter`) is paid beside its holder. Both are residuals below. Not tried: real bwrap, pid
reuse of `inv`, real TERM and HUP to stop.

### Pass 2 (the built head 65091202f, 2026-12-22)

**new Highs: 0** - every new failure errs short (tokens out with no process holding them). Breaker (opus; its scripts:
`breaker-2/`, beside pass 1's), a verifier and a guard-auditor; answers re-run on the head after them.

1. **Medium · signal · new** - a claimed deferred holder dies: an untagged one read as paid by an exit, and its tokens
   stayed out until the next (`p5.py`, a real `bga-token run`: 0/4). Answer: a claim keeps whose tokens it lent on
   (`_Look.lent`), and the audit leaves a deferred exit's holds to its refund: 4/4 on the next tick.
2. **Medium · ordering · new** - a dead holder behind a live process that holds nothing (`p2.py handover`: 3/4 for 50
   polls). Answer: the proxy is looked at again when its rows moved. `rowless_hidden` and `two_released` stay: UX-2083's
   residual.
3. **Medium · ordering · new** - a busy proxy put a dead holder's payment off for as long as it was busy (`p3.py
   handover_real`: 19.3 s). Answer: the least that five looks missed was paid; pass 3 broke it, and its answer 1 stands.
4. **Medium · ordering · new** - stop paid a live holder's token and left its hold open: `balanced: false` over a
   balanced pool (`p2.py stop_open`, `p3.py stop_marker`). Answer: no hold outlasts the stop's payments.
5. **Medium · failed-write · pre-existing** - an exit whose proxy read failed closed its live holder's hold and paid it
   (`p4.py proxy_eio_exit`: 5/4). Answer: that exit is deferred until a drain succeeds.
6. **Low, five** - round 254's Breaker Lows; `p3.py relay_live_hostns` is fixed (UX-2043).

### Pass 3 (d8524a487, the answers to pass 2; its scripts: `breaker-3/`)

**new Highs: 1**

1. **High · ordering · new** - the busy rule paid a live client's token: each of five looks met another client between
   its byte and its row (`p6.py windows`: 5/4; `real1.py`, forking clients: a false surplus in 15 of 15 runs). Answer: the
   rule is gone. A token is inferred missing only from a counted, quiet look; under traffic the audit pays a holder whose
   row and death it has both read, out of what no live holder's row names (`_pay_dead`). `real1.py`: 0 of 5 runs, the dead
   holder paid on the next tick.
2. **Medium · ordering · new** - that rule closed the hold of a client that had just given back (`p7.py living_race`).
   Answer: gone with it; `_gone_holders` reads the ledger again after judging.
3. **Medium · ordering · new** - a claim lent on from a stale tail (`p7.py claim_stale`: 1/4). Answer: it reads first.
4. **Medium · failed-write · new** - one failed count hid a dead holder (`p8.py gave_eio`). Answer: an uncounted look is
   taken again, and nothing is paid on it.
5. **Medium · failed-write · new** - a claim after a failed exit drain left a hold open past the stop (`p8.py
   eio_claim_stop`, `p6.py eio_claim`). Answer: the claim drains `undrained` too; the stop closes every exit's holds.
6. **Medium · identity · new** - a token paid before its row landed was refunded again once a claim lent it on (`p6.py
   late_then_claim`). Answer: a claim whose holders' rows name more tokens than it lends keeps none of them.
7. **Medium · ordering · pre-existing** - stop left one holder's tokens of two proxies open (`p6.py stop_two`). Answer: 5's.
8. **Low** - `p8.py outage_two_exits` holds now; the rest are round 254's Breaker Lows.

### Pass 4 (e8e2b398b, the answers to pass 3; its scripts: `breaker-4/`)

**new Highs: 0**

1. **Medium · failed-write · new** - a mint's byte read, the next proxy read failed and the count too: the last look stood,
   and the expiry closed and paid a live holder on it (`q1.py stale_look`: 5/4). Answer: a failed drain leaves no look.
2. **Medium · ordering · new** - the stop closed a dead holder's vault token, unpaid, for the element its row names (`q1.py
   stop_vault_tag`: 3/4). Answer: no exit closes a hold drawn from the vault; an element still running at stop had it too.
3. **Medium · failed-write · new** - the exit's drain and the claim's both failed, nothing was granted, and the stop never
   ended that run: a hold outlasted its payment (`q1.py two_eio_claim_stop`). Answer: the stop ends a run still owed.
4. **Medium · failed-write · pre-existing** - a close left pending by an outage takes the next sandbox's live hold (`q2.py`:
   5/4, the same on main). Filed as `UX-2730`.
5. Found while answering: `_living` asked its holders in a set's order, so seed 51's walk moved with the hash seed (14 of 64
   missed its defer). Answer: row order.

### Pass 5 (52a3b51a1, the answers to pass 4; its scripts: `breaker-5/`)

**new Highs: 0**

1. **Medium · ordering** - a holder tagged with the element holds a vault token first and a proxy token second: the exit
   closed the second, and its row, read back, closes the first (`r3.py rs_ve`). The lost token is pre-existing, the readers'
   disagreement new. Answer: the exit leaves only the vault holds after the last one it paid; one before it closes with it,
   as on main - 3 of 4 and `balanced` False, never a mint. No breaker ran on this answer: it returns that shape to main's.

## Outcome (round 254, 2026-12-22) — 🟢 Done

**Premise:** held, at both reads and past `_TAIL_MAX`.

### The gap and the close, measured

`PYTHONPATH=<tree> python3 /mnt/project-files/round-202-filings/ux1831/<repro>.py DIR`, after the drain (surplus, vault of 3):

| repro | main b3d24cb11 | here |
|---|---|---|
| `repro_give_back_eio.py`, EIO on open 1 or 2 | 2, 1 | 0, 3 |
| `repro_tail_max.py`, burst 8 | 2, 1 | 0, 3 |
| the same, burst 40 (the tail never catches up in the run) | 2, 1; at stop 2, 3 | 0, 1; at stop 0, 3 |
| `repro_transient_eio.py`, EIO on open 3, at stop | 3, 3 | 0, 3 |

`f3287b737`'s guard is green. The files that drive the broker or its harness: 1,508 passed, 1 skipped.

### Against what no test wrote down

Walk seeds 0 to 3850: 0 red. The breaker's two fuzzers since pass 4, 7,550 seeds with no ledger rotation: one failure, 65023,
which is `UX-2730`. Forking clients through one proxy (`real1.py`, `real2.py`), three runs: surplus 0, vault 4 of 4.

### Mutations verified red and reverted

42 over `broker.py` and `audit.py` for this row, `UX-2083` and `UX-2043`, each red. This row's:

| mutation | reddened |
|---|---|
| an unread drain booked at once | 25 |
| parked bytes sent home whatever the room | 6 |
| parked bytes not drained again | 1 |
| the stop leaves a byte undecided; decides without a last read | 1; 3 |
| an expiry on an unread ledger; on a look whose counts failed | 1; 5 |
| a failed proxy read keeps the last look | 1 |
| a claim leaves `undrained` behind; lends on from a stale tail | 1; 1 |

### Deviation from the Required Fix

One commit with `UX-2083`: the same four functions. Five breaker passes, not two: pass 3's High was in an answer to pass 2,
a rule that inferred a missing token from five busy looks, and it was removed, not tuned. `broker.py` and `audit.py` grew
past the size ledger's cells, adopted with `--force`. `UX-2730` and `UX-2731` filed.
