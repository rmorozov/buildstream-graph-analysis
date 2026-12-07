# UX-1835: a stale pid map outranks the acquire row's fifo

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1721` | **Found by:** the steward's deep breaker on PR 397 merged onto main `b05a49b2` (2026-12-06; pre-existing on main) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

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
