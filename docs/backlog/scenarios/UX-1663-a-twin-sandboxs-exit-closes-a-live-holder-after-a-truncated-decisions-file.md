# UX-1663: a twin sandbox's exit closes a live holder after a truncated decisions file

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's deep breaker on e685ac37 (`twin.py`, `twin2.py`, /mnt/project-files/steward-breaker-2026-12-04/brkc3/; harness seed 4235) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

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

## Required Fix

No closer (`_expire_unclaimed`, `_exit_once`, `_exit_dead_shims`) closes a holder whose sandbox identity is unknown
after a decisions restart; the final row carries no surplus for a give-back from such a holder.

## Out of Scope

The decisions file's own integrity.

## Acceptance Test

`twin.py` and `twin2.py`: no close row for the live client, final row `surplus 0`. Harness seeds 4235, 7362 and 10808 green; `twin3.py` books no surplus.
Mutation: drop the restart check in `_exit_once` (red).
