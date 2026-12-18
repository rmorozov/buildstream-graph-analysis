# UX-2083: an honest release into an exited element's proxy reads as a mint

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1663` | **Found by:** breaker brk213 pass 1 #8 (`release_after_exit.py`, `claim_orders.py exit1,expire,claim,release,exit2`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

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
