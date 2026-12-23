# UX-2763: one stall of the host reds the thinning offers' cell

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-2672 | **Found by:** PR 470's thread, its CI job 158573615909, 2026-12-23 | **Serves:** a session reading a red run | **Topic:** guards | **Area:** tests | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_relay_offers_its_tokens_to_who_waits.py`

## Motivation

The cell redded on a diff that touches no jobserver code, one return of seven late:

```text
back in the relay after [0.030, 0.030, 0.043, 0.030, 0.030, 0.303, 0.030] s
```

It bounds the slowest return at 0.2 s. A relay the host keeps off the CPU for 0.27 s inside one offer reads the same.

## Decomposition

surfaces: the cell's bound on how long an offer nobody takes stays away
input classes: a relay that runs; one stopped through one offer; one whose offers rest too long
gap: the worst of seven readings is the host's, the usual one is the relay's
track: mechanical

## Required Fix

Bound the usual return, tightly, and make the stopped relay a cell.

## Out of Scope

The rest of three ticks; what a waiter sees while a relay is off the CPU.

## Acceptance Test

One stop of 0.27 s passes; the old bound reds on it; offers that rest six ticks red, and only by this bound.

## Outcome

The median is bound at 0.05 s, where the slowest had 0.2 s. Beside 12 busy processes on 4 cores, 48 runs gave 337 returns:
every run's median was 0.030 s and none was late, so load alone did not reproduce it here, only the stop did.

| mutation | reddened |
|---|---|
| the old bound | the stopped cell |
| an offer rests 6 ticks | 2 of 2 |
| the same, without the new bound | none, so the bound is what reds |

```text
$ F=tests/unit/test_a_relay_offers_its_tokens_to_who_waits.py
$ python3 -m pytest -q -n2 $F -k nobody_waiting
2 passed in 7.58s

$ sed -i 's/assert usual < 0.05 and/assert max(back) < 0.2 and/' $F
1 failed, 1 passed in 7.69s
AssertionError: back in the relay after [0.031, 0.030, 0.031, 0.302, 0.040, 0.030, 0.031] s     rounded here

$ sed -i 's/^#define OFFER_TICKS 3 /#define OFFER_TICKS 6 /' tools/jobserver/client/token.c
2 failed in 7.69s
AssertionError: back in the relay after [0.061, 0.061, 0.061, 0.061, 0.071, 0.071, 0.061] s     rounded here
AssertionError: short of a token on 18 of 186 turns for 8 offers
```

**Deviation:** the 6-tick run's second cell redded on the width's bound first; without the new bound both passed.
