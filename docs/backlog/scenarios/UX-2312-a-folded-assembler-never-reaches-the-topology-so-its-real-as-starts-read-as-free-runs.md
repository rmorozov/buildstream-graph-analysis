# UX-2312: a folded assembler never reaches the topology, so its real as STARTs read as free runs

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** Codex pass 5 on #427 (4389172ef, lab.py:1070), 2026-12-19 | **Serves:** a lab run on a GCC staged `--with-as` | **Topic:** capture | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** none — open; no cell stages a folded toolchain and generates a topology from it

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
