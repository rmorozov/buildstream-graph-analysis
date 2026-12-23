# UX-2663: a reused pid brings an ended element back into the memory sum

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 249, reading `MemoryGate._measure` for a build of thousands of elements | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_the_patched_pool_fits_the_memory.py

## Motivation

The gate holds every decision row's pid for the whole build and calls the element live while that pid exists. The pid of
an ended sandbox can come back as any other process, and its element then counts at its finished peak. The row carries
the shim's `start`, which `joined_load` already compares; the gate does not. One live 1 GiB build, and an ended element
that peaked at 40 GiB whose pid is now another process (`repro.py` case F):

```text
over(31) -> True   withhold(5) -> rss_over
```

## Decomposition

surfaces: `tools/jobserver/memory.py` (`_sandboxes`' rows, the liveness test), `tools/jobserver/controller.py` (the lent table)
guards: a pid whose starttime is not the row's; a row with no `start`
gap: liveness by pid alone
track: one Decision with `UX-2610`, round 249

## Required Fix

Under the patch, a row whose `start` differs from the live pid's is an ended sandbox. A row without one keeps today's rule.

## Out of Scope

The Broker, which already compares it. A stock run and `--plan`'s gate, which count it as main does (`UX-2610`, architect).

## Acceptance Test

Case F counts one element; mutation: ignore `start` (container).

## Outcome (round 249, 2026-12-22) — 🟢 Done

**Premise:** held.

### The gap and the close, measured

```text
main   F an ended 40 GiB element's pid, reused   over True, rss_over
v11    F                                         over False, None
```

A row whose `start` is not the live pid's is an ended sandbox, under the patch only.

### Mutations verified red and reverted (2)

| # | mutation | reddened |
|---|---|---|
| F | start ignored | `test_a_token_taken_comes_back_when_what_runs_fits[a-small-one-grows]` and 1 more |
| Y | stock compares starts | `test_a_stock_gate_still_counts_a_reused_pid` |

### Deviation from the Required Fix

Patched only: comparing it in a stock run moved 4,894 of 24,000 fuzzed steps off main (the architect).
