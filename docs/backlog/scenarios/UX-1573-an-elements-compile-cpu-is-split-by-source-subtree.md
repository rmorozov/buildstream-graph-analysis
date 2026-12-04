# UX-1573: an element's compiler CPU is split by source subtree beside the split-candidate line

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 4, LLVM in fdsdk + fdsdk re-walk, 2026-12-04 (Ruslan's thread) | **Serves:** R1, R2 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

On `captures/fdsdk/5ec57a69-incremental-b4j4-47211049173` (L: target spirv-llvm-translator, cut llvm, EPYC 9V74 4/2 cores), `correlate`'s split-candidate line says llvm "runs 7.67 concurrent work processes inside one element" and leaves the split "a human decision". The tracer holds every `cc1plus` argv. By hand, TU counts from the ninja lines: llvm/lib 1,811 (41%), clang/lib 950 (22%), clang-tools-extra 640 (15%), llvm/tools 310, AMDGPU 166, lld 115 - the evidence a split needs, which bga never prints.

Write-up: project folder `outsider-walk-2026-12-04/outsider-walk-round4.md`.

## Decomposition

Surfaces: the tracer's per-element aggregation; `bga/correlate.py` split-candidate. Input classes: one source tree; several; generated sources under the build dir; no `-c` argument.

## Required Fix

Aggregate each element's compiler CPU by the `-c` source path, two levels under the source root, and print the top three subtrees with CPU-minutes on the split-candidate line.

## Out of Scope

Proposing the split; link and tablegen attribution.

## Acceptance Test

On L clang-tools-extra prints between 10% and 20% of llvm's compiler CPU; a fixture with two subtrees at 3:1 CPU prints 75%/25%; a mutation keying on the basename reddens it.

## Decision

```text
Route:     the tracer keys the compiler proper (`cc1`, `cc1plus`, `clang -cc1`) by its own input path (first source-
           suffix token not the value of -o/-dumpbase/-dumpdir/-MF/-MT/-MQ/-include/-main-file-name), sums its
           `cpu_us`, normalises `..`, strips the element's common directory and sums at depth 1 and 2; relative,
           `argv=cut` and pathless records go to a published unkeyed bucket; split-candidate prints the top three depth-1
Rejected:  the driver's `-c` (holds ~0 CPU); ninja-line TU counts (a proxy); depth 2 only (splits clang-tools-extra);
           basename keys
Files:     tools/native_trace/source_subtree.py (new); tools/bst_native_build_tracer.py (fold at `_KEYED` ~9119, finish
           ~9248, top-level `compile_cost_by_subtree`); bga/correlate.py (`_split_candidates` ~2667); bga/schemas.py;
           tests/unit/test_an_elements_compile_cpu_is_split_by_source_subtree.py; tests/unit/test_the_records_parse_in_pid_shards.py
Guard:     3:1 two-subtree fixture prints 75%/25%; same basename in two subtrees stays apart; `../` normalised; shard walk conserves
Mutation:  key on `os.path.basename` - the same-basename fixture reds
Class:     product
Invariant: subtree CPU + unkeyed = compiler-proper CPU in `binary_cost`, one shard = N shards; the seeded `_log` walk gains
           cc1plus records with paths under its faults plus `argv=cut`; breaker due
Split:     track A2, wave 2; L's 10-20% reading waits for the re-capture
Question:  none
```
