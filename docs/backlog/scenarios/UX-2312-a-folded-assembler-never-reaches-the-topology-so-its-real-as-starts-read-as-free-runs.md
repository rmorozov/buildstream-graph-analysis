# UX-2312: a folded assembler never reaches the topology, so its real as STARTs read as free runs

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** Codex pass 5 on #427 (4389172ef, lab.py:1070), 2026-12-19 | **Serves:** a lab run on a GCC staged `--with-as` | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_a_lab_run_is_refused_when_its_harness_lagged.py

## Motivation

`stage.stage()` (UX-2272) drops the assembler payload of a GCC configured `--with-as` and writes `"folded": ["as"]`
to `bga-model/toolchain.json`. `topology.py` (UX-2274) never copies it into `bga-topology.json`, so `lab.py`'s
`as_folded` lookup (line 1070) is always false: each real `as` START reads as uncharged and `free_runs` refuses a
valid run. It fails closed (a refusal, never a false pass).

## Decomposition

surfaces: `tools/vcpu/topology.py` (write the toolchain's `folded`), `tools/vcpu/lab.py` (`free_runs`' caller), `tools/vcpu/checks.py` (C2's tool set)
guards: a staged `--with-as` manifest generated into a topology; the lab's harness and C2 read `as` as folded
gap: two planes carry the toolchain; only the stager's reads `folded`
track: judgement

## Required Fix

Carry `folded` from the staged manifest into the topology (or have the lab read the manifest beside it), and use it in
`free_runs` and C2 alike.

## Out of Scope

Staging a real `--with-as` GCC in CI.

## Acceptance Test

A generated topology over a manifest with `"folded": ["as"]` makes a run whose `as` STARTs are uncharged pass
`free_runs`; with the flag dropped it is refused.

## Outcome (round 230, 2026-12-19) — 🟢 Done

**Premise:** held. `topology.write` copied the staged toolchain but never its `folded`, so `as_folded` read false.

### The gap, measured

```text
$ pytest -n0 -q tests/unit/test_a_lab_run_is_refused_when_its_harness_lagged.py -k Folded   # without the copy
E   assert [77] == []          # [folded=['as']]: the uncharged `as` START reads as a free run
```

### After

```text
$ pytest -n0 -q tests/unit/test_a_lab_run_is_refused_when_its_harness_lagged.py -k Folded
3 passed, 73 deselected
```

`write` reads `files/toolchain/bga-model/toolchain.json` when a toolchain dir is staged and writes `as_folded` into
`bga-topology.json`; `Lab.judge` (`free_runs`) and C2 (`checks.py`) already read that key, so both now agree.

### Mutations verified red and reverted (2)

| # | mutation | reddened |
|---|---|---|
| A1 | `as_folded` not written (b1386cade) | `[folded0]`: `assert [77] == []`, 1 of 1 |
| A2 | every staged toolchain reads folded (`or` for `and`) | `[folded1]`: `assert [] == [77]`, 1 of 1 |

### Deviation from the Required Fix

None. No GCC staged `--with-as` runs in a cell (Out of Scope); the manifest is written by hand.
