# UX-2274: a seeded generator writes a BuildStream project from named topology parameters

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-2270 | **Found by:** Ruslan, 2026-12-18 (the scenario lab, UX-2270's route) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

The owner's scenario lab (UX-2270) runs real bst, make, ninja and the LLVM and GCC tools with fake work at N
virtual cores, to find corner cases and per-tool costs across graph topologies, with no speed claims. This row is
the owner's topologies: thin and narrow, wide, giant and small recipes, heavy linkage.

## Decomposition

surfaces: tools/vcpu/topology.py, tests/unit/test_a_topology_is_named_by_its_parameters.py
guards: the one named below, plus the lane's shared walk guard
gap: the row does not exist
track: an implementer track on the model its block names, in a worktree

## Required Fix

Build the row the Decision below names, to its Guard and Mutation.

## Decision

The row as UX-2270's Decision v4.3 shapes it; "v4's", "v3.1's" and the lettered sections name parts of that
Decision, which is the full record:

```text
UX-2274    a seeded generator writes a BuildStream project from named topology parameters
Files:     tools/vcpu/topology.py, tests/unit/test_a_topology_is_named_by_its_parameters.py
Size:      ~640 (topology ~410, guard ~230)
Route:     (a), with Low (a): the name is topo-<sha12> of the canonical project parameters, the generator's
           version and the staged toolchain's manifest sha; the full sha256 sits in bga-topology.json; cores,
           arms, tenant, repeats and seeds belong to the lab plan, not the hash. bga-topology.json carries
           `defaults` (seconds per kind, `probe_s` 0), W (declared work) and CP (critical path) for C4. v4.3:
           every LTO function noinline and used; `partitions` P declares `ltrans0`..`ltrans<P>`, main the last
Guard:     v4's, plus: two plans over one project (cores 4 vs 64) give one name; a toolchain manifest change gives
           another; `defaults` round-trips; a `wide` W 128 x 256 units at 1 s gives W 32768 s and CP 32 s; an LTO
           element with partitions 4 declares five ltrans keys and writes noinline on each function
Mutation:  hash the plan with the project (two plans, two names: reds); also v4's
Class:     product
Invariant: none (writes files)
Proof:     none outside systems code
Model:     sonnet high (dev_track_model.py: a written Decision)
```

## Out of Scope

Speed claims and calibration to a real host (the owner's re-scope, UX-2270); contention, which fake work cannot model.

## Acceptance Test

The guard in the block above passes, and its named mutation reddens it (the `falsify` skill).
