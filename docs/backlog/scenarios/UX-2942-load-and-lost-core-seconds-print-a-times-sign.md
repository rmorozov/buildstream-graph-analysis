# UX-2942: load and lost core-seconds print a times sign

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** a browser check of PR 487's page parts, round 276, 2026-12-23 | **Serves:** R1, R3 | **Topic:** viewer | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_fold_label_reads_as_its_cell.py`

## Motivation

"Which windows ran the machine past its cores?" prints a load average as "44.00×" and lost core-seconds as "0.00×".
`load1`, `busy_cores` and `lost_core_seconds` in `bga/schemas.py` are declared `quantity: ratio`, which the page draws with a
times sign. None of the three is a ratio: one is a queue length, one a number of cores, one a time.

## Decomposition

surfaces: the interval columns in `bga/schemas.py`, the page's quantity table
inputs: a load, a number of cores, core-seconds
journey: reading the overcommitted windows
gap: no declared quantity is a plain number with decimals

## Required Fix

Each of the three prints in its own unit, and no column that is not a ratio is declared one.

## Out of Scope

The text report's own wording.

## Acceptance Test

On a page with an overcommitted window, no cell under Load, Cores busy or Lost core-seconds ends in "×".

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3776`](UX-3776-a-command-does-not-say-what-the-run-beside-it-holds-or-answers-a-mistake-with-silence.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.
