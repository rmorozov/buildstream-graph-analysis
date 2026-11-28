# UX-1398: an edge what-if says whether it removes work or only moves it alongside

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 3 on fdsdk, 2026-11-28 (Ruslan's thread) | **Serves:** R3, R2 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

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

## Decision

```text
Route:     a second replay splits the saving: removed = before - pruned-only replay (pruned tasks dropped, other edges
           kept); moved = pruned-only - after, capped per moved chain head over its displacement window: spare =
           max(0, C - sum CPU rate of the others running), bound = integral min(r_head, spare) dt / r_head; C =
           host_physical_cores (logical, labelled "physical unknown", as fallback); rate = Plane-2 cpu_us / replay
           duration; unattributed elements take the unresolved bucket's rate, printed with coverage; no native report
           -> "moved part unbounded by host capacity"
Measured:  capture A: removed 0.0%, moved 10.03 min replayed, bound at C=2 0.59 min (1.53 with unattributed at 0), both
           within 3 min of the measured 0.3; at C=4 4.51 min misses; cap783 doxygen edge: removed 20.1%, moved 0
Rejected:  whole-tail CPU/cores (falsified by the run: 3.15 accounted cores at C=2); logical cores as C (getrusage counts
           SMT siblings as full CPUs); stretch-only floor (negative at 2 physical)
Files:     bga/edge_whatif.py, bga/floors/cpu.py (headroom + ASSUMPTIONS: an SMT sibling adds no throughput), bga/cli.py
           (cmd_whatif passes run_store.nearby_native_report), bga/schemas.py (removed_us, moved_us, moved_bound_us,
           cores source), docs/design/architecture.md, tests/unit/test_an_edge_what_if_splits_removed_from_moved_work.py;
           bga/ingest/loader.py reads `cpu: N logical, M cores` from capture-context.txt beside an older run,
           tests/unit/test_an_older_run_reads_its_physical_cores_from_the_capture.py; CONVENTION unchanged
Guard:     pruning drop reads removed > 0, moved 0; reorder into a window at 2.5 others on 2 physical reads bound 0 while
           replayed moved > 0; onto idle cores bound = replay; no Plane 2 reads "unbounded"; older run reads its cores
Mutation:  return the unbounded moved saving; C = logical cores; drop the loader fallback - each reddens
Class:     product
Split:     one track (core + loader fallback), one commit
Question:  none
```

## Outcome
