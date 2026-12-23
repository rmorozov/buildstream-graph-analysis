# UX-3203: a relay test reds where its own process stalls a tenth of a second

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** UX-2760 | **Found by:** #500's CI on 7e4d5f376, 2026-12-23 | **Serves:** R4 | **Topic:** guards | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_waiting_build_gets_the_relays_offers.py`

## Motivation

`suite (4)`, job 159037068973: `test_a_relay_that_gets_none_for_ten_seconds_competes_again[short]` said "its next token after 1.0 s".
The test takes each token within 15 ms so that none rests. When its own process is off the CPU, one rests past `YIELD_S` (0.05 s) and
the relay is right to compete. On main `d6e9d0588`, one sleep put into the loop 0.6 s after its start:

```text
stall     0.1 s   0.2 s   0.3 s   0.6 s
red at    0.7 s   0.9 s   1.0 s   1.3 s       12 of 12 runs pass without it, beside 10 burners on 4 cores
```

## Decomposition

surfaces: that test's loop
inputs: a stall of the test's process shorter and longer than `YIELD_S`
journey: read a pull request's CI
gap: the test reads its own scheduling as the relay's choice
track: mechanical

## Required Fix

A run in which a token rested past `YIELD_S` is taken again, or counts from that rest.

## Out of Scope

The relay: it does what the protocol page says.

## Acceptance Test

With the sleep above in the loop the test passes, and a relay that competes after 5 s still reddens it.
