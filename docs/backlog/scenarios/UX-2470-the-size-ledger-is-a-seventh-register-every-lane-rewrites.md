# UX-2470: the size ledger is a seventh register every lane rewrites

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-2413 | **Found by:** UX-2413's Decision item 6 (deferred) and round 237's verifiers | **Serves:** every lane that lands while another is open, and the steward | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open

## Motivation

`tests/quality_reference.json` conflicted in 5 of the 11 catch-ups UX-2413 counted. Round 237 alone rewrote 28 of its
lines with `dev_sizes.py --adopt --force` (`git show fc1c30365 --stat`), and `--adopt` rewrites the `"paths"` key too,
which main carried as `["tools/vcpu/costs.py"]`: two lanes growing any tool files conflict there.

## Decomposition

surfaces: `tools/dev_sizes.py`, `tests/quality_reference.json`, `tests/unit/test_the_size_ledger_only_shrinks.py`, push-check
guards: two lanes each growing a different tool file merge in both orders
gap: a per-file ratchet committed beside every lane's code
track: judgement

## Required Fix

Two lanes growing different files merge with no conflict on the size ledger. The architect's proposed route: `dev_sizes.py
--check` measures the merge-base tree itself, and a forced raise is a `**Raises:**` line in the lane's own task file.

## Out of Scope

The six registers UX-2413 builds; `tests/quality_baseline.json`.

## Acceptance Test

UX-2413's walk gains a step that grows one tool file per lane; both orders merge clean and `dev_sizes.py --check` passes
on each merge. Read in the container; push-check's wall before and after is pasted.
