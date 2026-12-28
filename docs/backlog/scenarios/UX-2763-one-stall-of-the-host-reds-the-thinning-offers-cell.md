# UX-2763: one stall of the host reds the thinning offers' cell

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-2672 | **Found by:** PR 470's thread, its CI job 158573615909, 2026-12-23 | **Serves:** a session reading a red run | **Topic:** guards | **Area:** tests | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_relay_offers_its_tokens_to_who_waits.py`

## Motivation

The cell redded on a diff that touches no jobserver code, one return of seven late:

```text
back in the relay after [0.030, 0.030, 0.043, 0.030, 0.030, 0.303, 0.030] s
```

It bounds the slowest return at 0.2 s. A relay the host keeps off the CPU for 0.27 s inside one offer reads the same.

A second stall reds it too, seen once in some 60 cells under load: a make kept from its pipe leaves two copies there, the
relay sends one home and takes it back a tick later, and the cell counts that `release` row as an offer back too soon.

## Decomposition

surfaces: the cell's bound on how long an offer nobody takes stays away
input classes: a relay that runs; one stopped through one offer; a make that stalls; a relay whose offers rest too long
gap: the worst of seven readings is the host's, the usual one is the relay's
track: mechanical

## Required Fix

Bound the usual return, tightly; a stand-in make that never leaves two copies; each stall is a cell.

## Out of Scope

The rest of three ticks; what a waiter sees while a relay is off the CPU.

## Acceptance Test

Both stalls pass, forced and not by chance; the old bound and the old stand-in red on theirs; offers that rest six ticks
red, and only by the new bound.

## Outcome

The median is bound at 0.05 s, where the slowest had 0.2 s. The stop lands only while the relay is stopped with its byte
still in the vault (Codex: a late stopper missed the offer). The stand-in empties its pipe before it returns a copy.

```text
$ F=tests/unit/test_a_relay_offers_its_tokens_to_who_waits.py
$ python3 -m pytest -q $F -k nobody_waiting          16 runs, 8 at a time beside 12 busy processes on 4 cores
3 passed, in each of the 16
```

| mutation | reddened |
|---|---|
| the old bound | the stopped cell |
| the stand-in does not empty its pipe first | the stalling make, 3 of 3 |
| an offer rests 6 ticks | 3 of 3 |
| the same, without the new bound | none, so the bound is what reds |

```text
$ sed -i 's/assert usual < 0.05 and/assert max(back) < 0.2 and/' $F                      (readings rounded)
AssertionError: back in the relay after [0.030, 0.030, 0.030, 0.303, 0.030, 0.030, 0.031] s
$ sed -i '/one copy left by a stall/d' $F
AssertionError: 149 offers in 6.0 s
$ sed -i 's/^#define OFFER_TICKS 3 /#define OFFER_TICKS 6 /' tools/jobserver/client/token.c
AssertionError: back in the relay after [0.061, 0.061, 0.061, 0.061, 0.061, 0.061, 0.061] s
```

**Deviation:** none.
