# UX-2083: an honest release into an exited element's proxy reads as a mint

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1663` | **Found by:** breaker brk213 pass 1 #8 (`release_after_exit.py`, `claim_orders.py exit1,expire,claim,release,exit2`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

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
           left this proxy (by `fifo`, UX-1721) and keeps in `_held[element]` those whose pid is of this namespace and
           alive (`_holder_lives`), with every one an earlier look kept that still lives. The exit's missing tokens wait
           as `unclaimed`, with or without a decisions file; `_expire` pays them less what `_held` sums, closes the dead
           holders' holds and leaves the live ones' open. Each tick drains that proxy again: the give-back retires
           `unclaimed` as `drain_back`; a death empties `_held` at a look made before a clean read, so its last byte is
           in hand before the rest is paid. A new sandbox of the element claims the deferred tokens. Stop pays them all.
Rejected:  - pay at the exit and book the later give-back as its return: running + free is pool + 1 until then (J1);
           - a grace of one tick after the release row: a holder stopped between its row and its byte outlasts it;
           - judging a sandbox's own holders too: its pids are another namespace's and its exit is their death.
Files:     tools/jobserver/broker.py (`_living`, `_expire`, `_closed_tail`, `_claim`), tools/jobserver/audit.py
           (`_holder_lives`); tests/unit/test_a_proxy_token_is_refunded_once_by_the_fifo_it_left.py;
           tests/jobserver_harness.py (UX-2083's signature leaves `kept_out`)
Size:      70
Guard:     release after exit with and without a decisions file, beside a dead holder of the same exit; the claim orders;
           a holder stopped between its row and its byte; one killed there; a mint after the exit stays surplus.
Mutation:  the exit pays a live holder (red); the look made after the read (red); a released holder forgotten while it
           lives (red); the live hold closed by the exit (red).
Class:     product (R4)
Invariant: UX-1831's. Residuals: a holder whose acquire row never landed, or was erased, is unknown and paid at the exit;
           an unstamped holder's reused pid reads alive (UX-2085), its token out until stop.
Proof:     "Does somebody still hold it?" - the kernel's process table, for the pid (and start) the holder's own acquire
           row names; the row lands before the exit's drain, or the holder is unknown.
Split:     with UX-1831: the same functions.
Question:  none
```
