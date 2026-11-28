# UX-1398: an edge what-if says whether it removes work or only moves it alongside

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 3 on fdsdk, 2026-11-28 (Ruslan's thread) | **Serves:** R3, R2 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

fdsdk dropped `openssl → cmake-stage1` upstream (`c96095809`). `bga whatif --drop-edge` on the August capture
(`953683fb-cold-b4j4-36850726112`) predicted 3.75 → 3.58 h (−4.5%). On the same host class after the drop
(`dd4b4ece-cold-b4j4-41299870765`), the chain segment gcc-base end → python3 start went 38.7 → 39.0 min. The doxygen edge, which
prunes 27 elements, is trustworthy (−20%); the openssl edge only reorders work onto a saturated host.

## Decomposition

Input classes: a drop that prunes elements; one that only reorders; both. Surfaces: `bga/cli.py` whatif, `bga/correlate.py`
`project_without_edges`, the CPU floor in `bga/floors/cpu.py`. Needs CPU per element where Plane 2 has it; Plane 1 only otherwise.

## Required Fix

The what-if splits its saving into **work removed** (pruned elements) and **work moved alongside**, and bounds the moved part by a CPU
floor over the window it lands in (CPU-seconds of everything overlapping over physical cores). Without Plane 2 it says the moved
part is unbounded by host capacity.

## Out of Scope

Element what-ifs; analyze proposing edges (UX-1401).

## Acceptance Test

On `953683fb-cold-b4j4-36850726112` with its native report, `--drop-edge components/openssl.bst components/_private/cmake-stage1.bst`
reports work removed 0 and a moved saving within 3 min of the measured 0.3 min; the doxygen edge still reads −20 ± 1% as removed work.
A synthetic guard holds both classes; a mutation dropping the floor reddens it.

## Outcome
