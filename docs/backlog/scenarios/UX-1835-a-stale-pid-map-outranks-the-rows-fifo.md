# UX-1835: a stale pid map outranks the acquire row's fifo

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1721` | **Found by:** the steward's deep breaker on PR 397 merged onto main `b05a49b2` (2026-12-06; pre-existing on main) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`Broker._owner` and `_audit_wrapper_leaks` ask `_holder_element` (the raw log's pid map) before the row's `fifo`: an untagged host holder of e's proxy whose reused pid the map names f is not closed by e's exit; the audit refunds it as f's and e's exit pays it too. f done: the FIFOs sum to 5 of pool 4; f running: f's drain books the refund as a mint (surplus 1). 20/20 each, head and main (`/mnt/project-files/steward-breaker-2026-12-04/brk397/pidmap_double.py`, finding 5).

## Decomposition

surfaces: `_owner` and `_audit_wrapper_leaks` in `tools/jobserver/broker.py`
guards: f done and f running, decisions and none
gap: the pid map is a guess about a host pid; the row's fifo is what the holder read
track: judgement

## Required Fix

A row's `fifo` decides the owner when it names a proxy; the pid map only fills in a row without one.

## Out of Scope

A namespaced holder (`UX-1451`).

## Acceptance Test

`pidmap_double.py` reads sum 4 and surplus 0 in all four cells. Mutation: the pid map first again (red).

## Decision

The architect's, 2026-12-11, on main a9a73860, v3 after breaker passes 1 and 2 (brk213: no High open). Prototype diffs: (/mnt/project-files/laneC-round-214/laneC-protoA-v3.diff, /mnt/project-files/laneC-round-214/laneC-protoBC-v3.diff).

```text
Route:     Broker._source(fifo, own, key, pid_map) -> (kind, element). A row's fifo decides: `proxy` (its element, by
           `_fifo_of`), `vault` (== `_vault_id`, read once in `__init__`; unreadable: any non-proxy fifo is the vault,
           as today), `foreign` (neither). A row without one is `element`: its own, else the pid map's (host pid,
           `_holder_element`). `_runs` groups a scope by it; `_owner` and `_fifo_owner` are removed.
Rejected:  the pid map first (it guesses the latest sandbox with that number; the fifo is what the holder read); every
           non-proxy fifo as the vault (refunds a make's own pool into ours: brk213 pass 1 #5).
Files:     tools/jobserver/broker.py (`__init__` ~131, `_holder_element`..`_untagged` 379-402);
           tests/unit/test_a_proxy_token_is_refunded_once_by_the_fifo_it_left.py (new);
           docs/design/jobserver-protocol.md (the `closed` row, line 147: the order, `foreign_fifo`)
Size:      90 (25 product)
Guard:     /mnt/project-files/steward-breaker-2026-12-04/brk397/pidmap_double.py dec|nodec frun|fdone: FIFOs sum 4, surplus 0, all four;
           /mnt/project-files/laneC-round-214/rep/foreign_fifo.py tagged|untagged: vault 4 of 4. Both ported as cells of the new file.
Mutation:  the pid map before the fifo: all four pidmap cells red (frun surplus 1, fdone sum 5); a foreign fifo read as
           the vault: foreign_fifo vault 5 in both (measured).
Class:     product (R4)
Invariant: the lane's, stated in UX-1832.
Proof:     "which pool did this hold draw from" -> its acquire row's `fifo`, immutable once landed, against `_fifo_of`
           and `_vault_id`, both written once in `Broker.__init__` and never again.
Split:     track A, commit 1 of 4 (1835, 1838, 1832, 1834), sonnet high.
Question:  none
```

## Attacks

The lane's two design passes are in UX-1832's `## Attacks` (brk213, 2026-12-11). This row's: pass 1 #5; each answered in the Decision above or filed.
