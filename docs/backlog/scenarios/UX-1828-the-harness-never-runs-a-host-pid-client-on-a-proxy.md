# UX-1828: the jobserver harness never runs a host-pid client on a proxy FIFO

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1721` | **Found by:** round 202's breaker (`defer_double.py`, /mnt/project-files/round-202-breaker/brk/) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`spawn(element=None)` always reads the vault, so no seed puts an untagged host-pid holder on a sandbox's proxy.
The breaker's double refund (an untagged holder dying while its element's exit is deferred: vault 5, pool 4) lived
in exactly that gap while 4,050 seeds stayed green.

## Decomposition

surfaces: `Harness.spawn` and the client model in `tests/jobserver_harness.py`
guards: the walk with host-pid clients on proxies
gap: an actor the product meets the walk never draws
track: bounded

## Required Fix

The walk draws host-pid clients on proxy FIFOs.

## Out of Scope

A client in a third pid namespace.

## Acceptance Test

defer_double.py's schedule reached by a seed; `python3 -m tests.jobserver_harness 0 2000` 0 red at the head. Mutation: the round-202 fix to the audit skip reverted (a seed reds).

## Decision

The architect's, 2026-12-11, on main a9a73860, v3 after breaker passes 1 and 2 (brk213: no High open). Prototype diffs: (/mnt/project-files/laneC-round-214/laneC-protoA-v3.diff, /mnt/project-files/laneC-round-214/laneC-protoBC-v3.diff).

```text
Route:     `Harness.spawn(element=None, via=e)`: a host-pid client on a running element's proxy (fifo proxies[e], unit
           ("E", e)). The walk draws it; lets a reused unstamped host pid read another FIFO than its predecessor; maps a
           stale host pid to another element; books a foreign-FIFO client (ledger env, no pool env); and in a solo walk
           leaves a live or unvouched holder at stop. Every draw for these actors, `_next_move`'s included, comes from a
           second `random.Random(seed ^ K)`, so the pinned seeds keep their schedules.
Rejected:  the main stream (shifts 7362, 10808, 4924, 1009 - brk213 suspect); scripted repros alone (one window each).
Files:     tests/jobserver_harness.py (`spawn`, `_next_move`, the pid map, the stop, the kept-out signatures);
           tests/unit/test_the_walk_draws_a_host_client_on_a_proxy.py (new: each actor's counter > 0 over the tier's
           seeds, the pinned seeds' traces unchanged); `_SITES` (`_vouched`'s open becomes PAUSED)
Size:      100
Guard:     `python3 -m tests.jobserver_harness 0 2000` 0 red at the head, UX-2083's surplus kept out by its signature
           until that row lands; /mnt/project-files/round-202-breaker/brk/defer_double.py's schedule reached by a named
           seed; test_the_walk_interleaves_and_faults_every_paused_site green with `_vouched` PAUSED.
Mutation:  each fix of track A and B reverted in turn reddens a seed in 0-2000 (record it); one no seed reddens is named,
           its scripted cell stays its guard.
Class:     product (R4): the walk is the lane Invariant's guard
Invariant: the lane's (UX-1832), read by the walk's conservation oracle.
Proof:     none (harness only)
Split:     track D, after tracks A and B are merged.
Question:  none
```

## Attacks

The lane's two design passes are in UX-1832's `## Attacks` (brk213, 2026-12-11). This row's: pass 1 #8 (filed UX-2083) and the second-stream suspect; each answered in the Decision above or filed.
