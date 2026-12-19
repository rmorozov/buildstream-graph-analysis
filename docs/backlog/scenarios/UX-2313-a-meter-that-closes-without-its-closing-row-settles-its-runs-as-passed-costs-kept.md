# UX-2313: a meter that closes without its closing row settles its runs as passed, costs kept

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** Codex pass 5 on #427 (4389172ef, lab.py:1127-1131), 2026-12-19 | **Serves:** the per-tool cost table, which must read only judged runs | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_a_lab_run_is_refused_when_its_harness_lagged.py

## Motivation

`Lab.settle` (UX-2275) reads the meter's closing row into `no_sample()`. When the accountant was killed after a run's
drop, or its records file tore before the closing row, `no_sample()` returns `undefined`; settlement collects only
explicit `refuse` verdicts, so the run stays `passed` and keeps its costs. It fails open: an unjudged run feeds the
cost table. High because the lab's one promise is that a number it prints was judged.

## Decomposition

surfaces: `tools/vcpu/lab.py` (`settle`), `tools/vcpu/costs.py` (the table's run filter)
guards: a records file with tick and drop rows and no closing row
gap: `undefined` is treated as not-refused
track: judgement

## Required Fix

Once the meter has stopped, missing closing evidence makes each of its runs `unjudged` (or refused) and takes its costs
back, as a refusal does.

## Out of Scope

Why an accountant dies; the closing row's format.

## Acceptance Test

A records file with tick and drop rows and no closing row settles every run as not `passed` and with no `costs`;
with the `undefined` branch mapped back to pass, the guard reds.

## Outcome (round 230, 2026-12-19) — 🟢 Done

**Premise:** held. A meter that stopped with ticks and a drop row and no closing row left its run `passed` with costs.

### The gap, measured

```text
$ pytest -n0 -q tests/unit/test_a_lab_run_is_refused_when_its_harness_lagged.py -k no_closing_row   # b1386cade's settle
E   AssertionError: assert ('passed', [], True) == ('refused', [...mple'], False)
```

`no_sample()` answers `undefined` without a closing row, and `settle` counted only `refuse`: the run kept `passed`
and its `costs`, and `costs.annotate` reads every run whose verdict is not `refused`.

### After

```text
$ pytest -n0 -q tests/unit/test_a_lab_run_is_refused_when_its_harness_lagged.py -k "closing_row"
4 passed, 70 deselected
```

Once the meter has stopped, `settle` turns `undefined` into a `no_sample` refusal labelled "meter stopped without its
closing row"; the run reads `refused`, its costs go, and `CheckedLab.settle` takes C1-C4 back to unjudged.
`judge()` still leaves `undefined` alone: the meter is live while a run is judged.

### Mutations verified red and reverted (2)

| # | mutation | reddened |
|---|---|---|
| A1 | `settle` keeps `undefined` (b1386cade's behaviour) | `[False]`: `('passed', [], True)`, 1 of 1 |
| A2 | `settle` refuses every meter, closing row or not | `[True]`: `('refused', [...], False)`, 1 of 1 |

`run_rows` in `test_every_modelled_capture_is_checked_for_six_invariants.py` was itself a meter with no closing row;
it gains one, so its settle test still reads a failing checker and not this refusal.

### Deviation from the Required Fix

None. `costs.py`'s filter is unchanged: a refused run was already out of it.
