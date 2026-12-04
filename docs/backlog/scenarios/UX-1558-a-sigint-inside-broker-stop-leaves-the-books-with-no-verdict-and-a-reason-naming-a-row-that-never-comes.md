# UX-1558: a SIGINT inside Broker.stop leaves the books with no verdict and a reason naming a row that never comes

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1519` | **Found by:** the round-184 `UX-1519` breaker (reproduced on the split and on the tree before it) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_an_interrupt_in_any_stop_leaves_a_final_row_naming_a_row_that_exists.py`

## Motivation

`brk1519/sigbroker.py` (round-184 scratchpad) pauses 0.2 s at the start of `Broker.stop` and sends a real SIGINT
0.1 s in. The ledger ends with the controller's final row only:

```text
balanced=None  unknown="a broker owns the audit: its final row carries the verdict"   (no broker final, no error row)
```

Unforced: 1 of 180 runs before the split, 0 of 180 after. `PoolShutdown._step` (`tools/jobserver/shutdown.py:46-57`)
catches `Exception` only, so a `KeyboardInterrupt` writes no error row, and nothing writes the `unknown` it records.
A SIGINT inside the admission or controller `stop` already reads "stop() raised". Suspect, unreproduced: one run
with element and proxy mismatched read `balanced=False` with debt, lent and outstanding all 0 (seed 9, ledger lost).

## Decomposition

surfaces: `PoolShutdown` in `tools/jobserver/shutdown.py`; `summarize_jobserver_books` in `tools/jobserver/ledger.py`
guards: a SIGINT at each actor's `stop` leaves a final row whose reason names a row that exists
gap: `BaseException` in the shutdown order
track: judgement, systems

## Required Fix

Catch `BaseException` in `_step`, write the error row, finish the order, and re-raise after the last final row.

## Out of Scope

The tracer's TERM and HUP handlers around `Pool`.

## Acceptance Test

`sigbroker.py` at each actor: every `balanced=None` names a row present in the ledger. Mutation: `except Exception`
(red).

## Outcome

**Round 186, 2026-12-04.** `PoolShutdown._step` catches `BaseException`. It writes the `<loop>-stop` error row,
then, unless the worker's own final row landed after the step began, a stand-in final row for it with
`balanced=None` and `unknown=_STOP_RAISED`. The check scans the ledger from the size taken before the step.
An interrupt is re-raised to `stop`, which finishes the order and re-raises it after the broker's row. A
plain `Exception` is still swallowed.

### The gap, measured

`sigbroker.py` is not on disk, so the guard is the parametrised repro: {admission, pool, broker} x
{before, after its final row} x {raise, real SIGINT}.

```text
$ pytest -q tests/unit/test_an_interrupt_in_any_stop_leaves_a_final_row_naming_a_row_that_exists.py   # 096c0fd03
11 failed, 2 passed        (the 2: broker-after, whose final row had landed)
```

### After

```text
13 passed
```

The breaker found a single SIGINT landing in `_ledger_size`, before `_step`'s `try`, which left `_STOP_RAISED`
naming no row: 5-12 of 2000 runs in `onesig.py`, and 66 of 1500 in the tracer's copied ledger in `tracer1.py`.
The step's bookkeeping now runs under `UX-1535`'s guard, and only `worker.stop` itself is open to a signal.

### Mutations verified red and reverted

| # | mutation | reddened |
|---|---|---|
| A1 | `except Exception` in `_step`, the row's own | 10 of 12 parametrised |
| A2 | no stand-in final row | 2, plus 2 in `test_the_pool_stops_in_one_order.py` |
| A3 | a stand-in written even after a real final row (`_final_since` dropped) | 4 |
| A4 | the worker's stop never open to a real signal (`stepping = False`) | `test_a_real_sigint_still_cuts_a_workers_own_stop_short` |
| A5 | every error row written as `admission-stop` (breaker M23) | 9 |
| A6 | `stop`'s handler leaves later rows' `unknown` unset (breaker M24) | 6 |

`test_the_pool_stops_in_one_order.py` asserted the defect: a raised step had no final row. It now asserts the
stand-in. The opus verifier ran every actor x {before, after, Exception after}: a real broker verdict
(`balanced=True vault=3`) is never followed by a stand-in.

`UX-1640`'s harness pin (round 191) flipped at the merge with main and `UX-1558` left `kept_out`: it reddens only with both
the `broker-stop` error row and the stand-in final row removed, since the harness accepts either as the reason.

### Deviation from the Required Fix

A stand-in final row, which the Required Fix does not name: the error row alone leaves the controller's
"a broker owns the audit" naming a row that never comes.

