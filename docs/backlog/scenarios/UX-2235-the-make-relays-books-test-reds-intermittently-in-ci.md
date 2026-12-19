# UX-2235: the make relay's books test reds intermittently in CI

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-1910 | **Found by:** lane P CI on PR #426 (1529e0cc6) and main's bst-tests on 2346e988, round 224, 2026-12-18 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** test_a_minted_pools_books_hold_under_every_fault.py

## Motivation

Two cells of `tests/unit/test_a_minted_pools_books_hold_under_every_fault.py` red once each in CI on trees where the
same job is otherwise green. On #426 at 1529e0cc6, `test (3.12)` red
`test_a_daemon_holding_the_lifeline_never_holds_the_outer_recipe[(sleep 20 &), make SIGKILLed]` with `running + free 7,
vault 6` (pool 4), on Python identical to 3867e5bd0, where the job was green. Locally it passed 15 of 15 runs. On main
2346e988, bst-tests red `test_relay_mains_hand_off_never_mints[no kill]` with `vault 4 at most, 4 + -1`. A negative
`opened` or a running + free past the pool is either a books defect in the relay or a sampler that reads mid-move.

## Decomposition

surfaces: the make relay's hand-off (`relay_main`), the cell's sampler `relay_main_cell`
input classes: a reap with a daemon holding L, a clean hand-off, CI load
guards: the two cells under load (stress-ng or a parallel suite) for N runs, the sampler read under one lock

## Required Fix

Decide whether the over-read is in the relay or the sampler. Fix the relay if its books move a token twice. Otherwise
make the sampler read running and free as one snapshot.

## Out of Scope

The bst keeper (UX-2220): neither cell runs it.

## Acceptance Test

Both cells, 200 runs under CPU load in the container: no over-read, and a mutation that releases before `g` reddens
the first (container).

## Outcome (round 229, 2026-12-19) — 🟢 Done

**Premise:** falsified as a relay or sampler defect: both reds are the test file's own `Audit` stand-in, which read the
ledger, then judged liveness, and refunded a holder whose release row landed between the two (`UX-2310`).

### The gap, measured

```text
# main's stand-in with time.sleep(0.05) between its ledger read and its liveness test
$ pytest -n0 -q "tests/unit/test_a_minted_pools_books_hold_under_every_fault.py::test_a_daemon_holding_the_lifeline_never_holds_the_outer_recipe"
E   AssertionError: (sleep 20 &), make SIGKILLed: running + free 7, vault 6
E   AssertionError: sleep infinity &, make SIGTERMed: running + free 6, vault 6
E   AssertionError: (sleep 6 &), a clean stop: running + free 6, vault 6
3 failed in 7.60s
```

The first line is #426's red byte for byte; `[no kill]`'s `vault 4 at most, 4 + -1` reds the same way (UX-2310).

### After

```text
# UX-2310's stand-in (liveness first, then a second read), the same 50 ms in each of its two windows
3 passed in 7.50s
```

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| A1 | the stand-in's old order, the 50 ms window | the three daemon cells, above; `[no kill]` 3 of 3 (UX-2310) |

### Deviation from the Required Fix

Superseded by `UX-2310` (round 229, #428), which carries the fix; the sampler is unchanged, and the Acceptance Test's
200 loaded runs were not run: the mutation window reproduces both reds deterministically.

