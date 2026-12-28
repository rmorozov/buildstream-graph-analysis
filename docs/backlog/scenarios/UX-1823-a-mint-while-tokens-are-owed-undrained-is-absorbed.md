# UX-1823: a mint while an element's tokens are owed undrained is absorbed

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** `UX-1663` | **Found by:** round 202's UX-1663 track (the proxy-room rule; seed 1613) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3760; the guard is that row's

## Motivation

`UX-1663` bounds the `unclaimed` credit by the proxy's room (lent - acquires + releases - booked), so a mint past
it stays surplus. Tokens owed `undrained` still retire byte for byte, as on main: a client minting while its element
owes undrained tokens has those bytes booked as give-backs. Limiting `undrained` by the room too reds seed 1613,
where an erased release row (`UX-1642`) makes honest bytes read as a mint. The breaker also reasoned (not reproduced)
that an acquire landing during a drain, after the count was read, leaves the room too large by its tokens - closed
by `UX-1663`'s second review (the room subtracts the larger of the two acquired counts); the `undrained` side stays.
An acquire row landing after the drain's second count still lets a mint retire `unclaimed` (surplus 0 on
`da6aae6e7` and its parent; `/mnt/project-files/round-202-filings/ux1838/test_brk.py::test_mint_with_acquire_row_after_gave`):
no drain can tell a mint from honest bytes while a holder's acquire row is unwritten.

## Decomposition

surfaces: `_drain_proxy` and `_book_drain` in `tools/jobserver/broker.py`
guards: a mint while undrained, with and without an erased release row
gap: an erased release and a mint read the same from the proxy
track: judgement

## Required Fix

A mint while tokens are owed undrained is booked surplus unless an erased row explains it, in which case the final row says so.

## Out of Scope

A mint inside an `unclaimed` window (`UX-1663`).

## Acceptance Test

A scripted mint while undrained reads surplus; seed 1613 green. Mutation: undrained retired byte for byte again (red).

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3760`](UX-3760-the-pool-s-books-give-a-wrong-verdict-when-a-row-a-witness-or-a-holder-is-missing.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): EIO'd drain at exit, live holder keeps 3 (row landed), client writes 3 more bytes; also ux1838 test_mint_with_acquire_row_after_gave.

```text
lent 3 debt after failed drain {'a.bst': {'undrained': 3}}
minted past debt 0 surplus 0 debt {}
E   AssertionError: mint absorbed: surplus 0
```
