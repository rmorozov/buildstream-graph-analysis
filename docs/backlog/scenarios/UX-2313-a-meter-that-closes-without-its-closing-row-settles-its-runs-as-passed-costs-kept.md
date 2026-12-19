# UX-2313: a meter that closes without its closing row settles its runs as passed, costs kept

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** Codex pass 5 on #427 (4389172ef, lab.py:1127-1131), 2026-12-19 | **Serves:** the per-tool cost table, which must read only judged runs | **Topic:** capture | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** none — open; `settle` is tested with a closing row present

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
