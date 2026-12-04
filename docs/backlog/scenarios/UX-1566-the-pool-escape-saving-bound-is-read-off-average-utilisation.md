# UX-1566: the pool-escape saving bound is read off average utilisation

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1542` | **Found by:** Codex on #365 at `6e801915f`, 2026-12-04 ([thread](https://github.com/rmorozov/buildstream-graph-analysis/pull/365#discussion_r4793468557)) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`gain_bound` (`tools/native_trace/pool_escapes.py:170-179`) takes useful width as subtree CPU over wall, which is
average utilisation, a lower bound on usable concurrency, and then calls the result an upper bound on the saving.
Codex's case: three independent 1 s jobs under `make -j2` give 3 s CPU over 2 s wall, `(1.5, 0)`, while width 3 saves
1 s. `_escape_line` (`bga/findings.py`) prints that as "more pool tokens save at most 0.00 s", advice the data cannot
support. Fixing guide §5: an instrument that reads a proxy for the thing it names.

## Decomposition

surfaces: `pool_escapes.gain_bound`, `bga/findings.py` `_escape_line`
guards: `test_the_gain_bound_is_work_over_wall_against_the_width_used` asserts the current formula
gap: no case where jobs are independent and the width used is below their count
track: judgement (a bound from the observed peak and the jobs' own spans, or none)

## Required Fix

The saving is stated as an upper bound only when the scheduling data supports one (for example the most jobs ready
at once from their own START/END spans); otherwise it reads unknown, or is labelled a projection with its assumption.

## Out of Scope

The reader's memory (`UX-1565`).

## Acceptance Test

Three independent 1 s jobs under `-j2`: the finding does not say "at most 0.00 s". Mutation: the CPU-over-wall bound
restored (red).

## Outcome
