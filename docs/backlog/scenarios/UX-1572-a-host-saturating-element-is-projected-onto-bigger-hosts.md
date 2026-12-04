# UX-1572: an element that saturates its host says what 8, 16 and 32 cores would buy it

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 4, LLVM in fdsdk + fdsdk re-walk, 2026-12-04 (Ruslan's thread) | **Serves:** R5, R1, R3 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

On `captures/fdsdk/5ec57a69-incremental-b4j4-47211049173` (L: target spirv-llvm-translator, cut llvm, EPYC 9V74 4/2 cores), llvm is 136.5 of 139.4 min and keeps 3.81 of 4 logical cores busy (`cpu_per_wall_second`), 95.6% of it `cc1plus`, 148 s serial. `analyze` says "chain-bound … make these elements faster" and Certified Floors says max-jobs is "a separate, currently unmodeled axis"; `correlate` says "a `cc1plus` problem". By hand from the same report: 148 s + 31,000 CPU-s / 16 ≈ 35 min, 35-45 min with ninja's own chain, at 8 physical / 16 logical, which is the agent-sizing question and Ruslan's LLVM selling story.

Write-up: project folder `outsider-walk-2026-12-04/outsider-walk-round4.md`.

## Decomposition

Surfaces: `bga/correlate.py` per-element rows; `bga/report/text.py` Key Findings. Input classes: one element over half the wall at >= 90% of logical cores; under 90%; SMT host; no CPU samples.

## Required Fix

For an element over half the wall, print its CPU-seconds, serial seconds and mean width, and `serial + (CPU - serial CPU) / N` for N = 8, 16, 32 logical, labelled a lower bound (ninja's own critical path is not modelled) with the SMT caveat when physical < logical.

## Out of Scope

Ninja/make graph integration; recommending a host.

## Acceptance Test

On L the line reads 30-45 min at 16 logical; a fixture with a 120 s serial stretch and 3,750 CPU-s projects 345 s at 16 (the serial stretch's CPU is subtracted too); a mutation dropping the serial term reddens it. A 16-core capture (UX-1280's host) is the falsifier, recorded in Outcome when it exists.

## Decision

```text
Route:     new bga/element_scaling.py: for an element over half the Plane 1 wall at >= 90% of logical cores, project
           `serial + (CPU - serial x serial_cores_line) / N` for N = 8, 16, 32 from binary_cost `measured_cpu_us`,
           serial wall and run_context cores; labelled a lower bound (ninja's own chain unmodelled), SMT caveat when
           physical < logical; under 90% "not host-bound at X of N"; one Plane 2 finding plus correlate's row
Rejected:  no serial CPU subtracted (not a bound once a stretch uses > 1 core); serial CPU = wall x 1.0 (overstates);
           a ninja graph model (out of scope)
Files:     bga/element_scaling.py (new); bga/findings.py (Plane 2 block ~2505-2560); bga/correlate.py (`_recommend`);
           bga/provenance.py; bga/schemas.py; tests/unit/test_a_host_saturating_element_is_projected_onto_bigger_hosts.py
Guard:     that file - 120 s serial and 3,750 CPU-s project 345 s at 16; L's figures at N = 4 project <= its span
           (the lower-bound property); 2.0 of 4 cores prints no projection
Mutation:  drop the serial term (345 -> 225) - reds
Class:     product
Invariant: none
Split:     track C with UX-1576, wave 2
Question:  none
```
