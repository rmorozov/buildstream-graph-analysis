# UX-2083: an honest release into an exited element's proxy reads as a mint

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1663` | **Found by:** breaker brk213 pass 1 #8 (`release_after_exit.py`, `claim_orders.py exit1,expire,claim,release,exit2`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_an_exit_pays_no_live_holders_token.py`

## Motivation

A live holder of e's proxy outlives e's sandbox; e's exit refunds its token (`sandbox_exit`), and its honest release then lands in e's proxy, where the next drain books it as surplus. `python3 -I /mnt/project-files/laneC-round-214/rep/release_after_exit.py <tree> <dir> nodec|dec`: surplus 1 in both modes, on main and on the lane C prototype. A false mint accusation; it blocks UX-1828's 0-red walk, which keeps it out by signature until this lands.

## Decomposition

surfaces: `note_done`, `_drain_proxy`, `_book_drain` in `tools/jobserver/broker.py`
guards: release after exit, nodec and dec; the claim orders
gap: the exit pays a live holder's token before the holder gives it back
track: judgement

## Required Fix

An exit does not pay a live holder's token twice: either its later give-back is booked as the return of what the exit paid, or the exit defers that token until the holder dies or releases.

## Out of Scope

A real mint (stays surplus); a dead holder (UX-1832).

## Acceptance Test

Both modes read surplus 0, vault 4; a mint after the exit stays surplus. Mutation: book the give-back as surplus again (red).

## Decision

The session's, 2026-12-22 (lane J; its Invariant is UX-1831's).

```text
Route:     The exit defers a live holder's token. `_drain_proxy` looks, before it reads, at the tail's open holds that
           left this proxy (by `fifo`, UX-1721) whose pid is of this namespace and alive (`_holder_lives`), kept as
           `held`; `kept` is their sum plus what living released holders may still be writing back
           (`_HolderTail.let_go`: a release row lands before its bytes), at most the proxy's room: one `_Look`. The exit's missing
           tokens wait as `unclaimed`, with or without a decisions file; `_expire` pays them less `kept`, closes the
           dead holders' holds and leaves the live ones' open. A tick drains that proxy again when it has bytes, when a
           held pid is gone, or when the last look is out of date: the give-back retires `unclaimed` as `drain_back`; a
           death is paid after a clean read. A claim lends the deferred tokens and keeps who holds them (`lent`): one that
           dies later is refunded to the proxy. The leak audit pays a dead one of a deferred exit from what no live
           holder's row names (`_pay_dead`), however busy the proxy. An exit whose drain failed is deferred too. Stop pays and closes them all.
Rejected:  - pay at the exit and book the later give-back as its return: running + free is pool + 1 until then (J1);
           - a grace of one tick after the release row: a holder stopped between its row and its byte outlasts it;
           - judging a sandbox's own holders too: its pids are another namespace's and its exit is their death.
Files:     tools/jobserver/broker.py (`_Look`, `_living`, `_stale`, `_expire`, `_pay_dead`, `_closed_tail`, `_claim`),
           tools/jobserver/audit.py (`_holder_lives`, `let_go`); tests/unit/test_an_exit_pays_no_live_holders_token.py;
           tests/jobserver_harness.py (UX-2083's signature leaves `kept_out`)
Size:      130
Guard:     release after exit with and without a decisions file, beside a dead holder of the same exit; the claim orders;
           a holder stopped between its row and its byte; one killed there; a mint after the exit stays surplus.
Mutation:  the exit pays a live holder (red); the look made after the read (red); a released holder forgotten while it
           lives (red); the live hold closed by the exit (red); a rowless payment's room left open (red);
           a claimed holder read as paid (red); a dead holder on a busy proxy never paid, or paid what a live one's row names (red).
Class:     product (R4)
Invariant: UX-1831's. Residuals: a holder whose acquire row never landed, was erased, or lands after the payment is unknown
           and paid at the exit; a process that gave its token back and lives on hides one
           rowless token of the same exit until it ends, as does a proxy that is never quiet (its byte may still be coming); an unstamped holder's reused pid reads alive (UX-2085), its token out until stop. A vault
           token held under a proxy one by a holder tagged with the element closes with the exit, unpaid (pass 5).
Proof:     "Does somebody still hold it?" - the kernel's process table, for the pid (and start) the holder's own acquire
           row names; the row is read by the payment's own read of the ledger, or the holder is unknown.
Split:     with UX-1831: the same functions.
Question:  none
```

## Attacks

Breaker design pass 1 (2026-12-22, **new Highs: 2**) is pasted whole in UX-1831's `## Attacks`. This row's findings are 1
(a rowless payment's open room), 4 (a claim forgets the live hold), 7 (a byte in flight at the first look), 8 (a released
holder hides a dead one), 9 and 11, answered there.

## Outcome (round 254, 2026-12-22) — 🟢 Done

**Premise:** held.

### The gap and the close, measured

```text
$ python3 -I /mnt/project-files/laneC-round-214/rep/release_after_exit.py <tree> DIR nodec|dec
main b3d24cb11   nodec vault 4 pool 4 surplus 1 | dec vault 4 pool 4 surplus 1
here             nodec vault 4 pool 4 surplus 0 | dec vault 4 pool 4 surplus 0
```

A mint after the exit still reads surplus 1 (`test_a_release_after_the_exit_is_no_mint`). While the holder lives the vault
reads 3 of 4, where main read 4 with one still held: 5 running or free of 4. The suite's and the fuzzers' figures are
`UX-1831`'s.

### Mutations verified red and reverted

| mutation | reddened |
|---|---|
| the exit pays a live holder | 62 |
| the look taken after the read | 1 |
| a released holder forgotten while it lives | 12 |
| the live hold closed by the exit: tagged; untagged | 6; 3 |
| a rowless payment's room left open | 2 |
| late rows unseen; the look not taken again | 13; 23 |
| a dead holder never paid on a busy proxy; paid what a live one's row names | 6; 1 |
| a claim keeps no holder; keeps one an exit paid | 3; 1 |
| the stop keeps the holds: before its drain; at it | 4; 18 |
| the exit closes a vault hold; skips one under a proxy hold | 4; 2 |
| a run still owed is not ended at the stop | 1 |

### Deviation from the Required Fix

The second of its two routes. What it cannot see is in the Decision's residuals. `_living` first asked its holders in a set's
order, so a walk moved with the hash seed: seed 51 missed its defer in 14 of 64 processes, 0 of 64 in row order.
