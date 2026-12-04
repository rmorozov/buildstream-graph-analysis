# UX-1573: an element's compiler CPU is split by source subtree beside the split-candidate line

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 4, LLVM in fdsdk + fdsdk re-walk, 2026-12-04 (Ruslan's thread) | **Serves:** R1, R2 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_an_elements_compile_cpu_is_split_by_source_subtree.py`, `tests/unit/test_the_records_parse_in_pid_shards.py`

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

## Outcome

Track A2. L is not on this machine (`captures/fdsdk/` absent), so the 10-20% clang-tools-extra reading waits for the
re-capture the Decision's Split names; the 3:1 fixture stands in.

**Gap measured** (c73242de, the 3:1 two-subtree fixture: four `cc1plus` at 3 s, three under `/src/llvm`, one under
`/src/clang`, through `load_and_summarize` and `_split_candidates`; `line.py` in the track's scratch):

```text
title: llvm.bst holds 90.0% of the critical path and runs 7.67 concurrent work processes inside one element (None of them)
'compile_cost_by_subtree' in report: False
```

**Close measured**: `tools/native_trace/source_subtree.py` keys the compiler proper (`cc1`, `cc1plus`, `clang -cc1`,
and a `clang -c`/`-S` driver with no `-cc1` child in its span, clang's in-process default) by its first
source-suffixed token that is no separate-value option's value (`-D`, `-I`, `-isystem`, `-include`, `-o`, `-MF`, ...;
a driver's `-MD` takes none), `normpath`'s directory. `finish` takes the tree from the top-level component holding the
most CPU, strips its common directory, publishes `depth_1`/`depth_2` (top 10, then one `rest` row) and `unkeyed`
(relative, `argv=cut`, pathless, `outside_tree`). The hook's `argv=cut` rides the record as `argv_cut`. Invariant,
`source_subtree.invariant_holds`: per element and depth, named + rest + unkeyed = `compiler_cpu_us` = the
compiler-proper rows of `binary_cost` (cc1, cc1plus, clang -cc1, in-driver clang); summed in `Plane2Fold._SUMMED`,
drivers resolved at `finish`, sorted by CPU then name, so N shards = 1 shard (also with one element in every shard).
The line names up to three depth-1 subtrees with CPU, `.` as `(top level)`, and the unattributed share at >= 5%.

```text
3:1:      ...inside one element (None of them); compiler CPU by source subtree: llvm 9.0 s (75.0%), clang 3.0 s (25.0%)
one dir:  ...inside one element (None of them); compiler CPU by source subtree: (top level) 9.0 s (100.0%)
$ python3 -m pytest -n 2 -q <312 files dev_touching.py --base c73242de names>      (at 3331d241, before the holds)
7036 passed, 79 skipped, 6 warnings in 644.24s (0:10:44)
$ python3 -m pytest -n 2 -q <guard, shards, both fold files, destination, granularity>   (after the holds)
96 passed in 8.47s
```

Fixtures moved by the change: `sandbox_shards/report.json` gains the block (nothing else moved; the re-baseline
test drops it); `_log` gains seven `cc1plus` and three clang processes per sandbox, so
`test_the_fold_reads_each_command_once.py` re-pins both digests (the old ones reproduce with those and the block
removed). The block is terminal-only in `bga/plane2.py` (correlate's line reads it) and classed in
`bga/disclosure.py` (subtree and root `A`, sums `C`); `bga/schemas.py` needed nothing. A spine-led record keys on
the spine's unframed argv, which carries no `argv=cut`. Deviation: CPU prints through `qty.duration` (seconds below
90 s), not as CPU-minutes.

**Mutation table** (each applied to `source_subtree.py` or `bga/correlate.py`, the guard file and the shard file
run, both restored from copies; 39 passed after):

| mutation | reddened | count |
|---|---|---|
| key on `os.path.basename(path)` (the Decision's) | same basename in two subtrees, every keyed test, shard walk | 24 failed, 15 passed |
| key without `normpath` | `..` normalised; stray input outside the tree | 2 failed, 37 passed |
| key an `argv=cut` record by its argv | unkeyed bucket; shard walk x6 | 7 failed, 32 passed |
| V1: drop `-D`, `-I` from the value options | option values are never the input | 1 failed, 38 passed |
| V1b: drop `-o`, `-MF`, `-MT` (and, alone, `-include`) | option values are never the input | 1 failed, 38 passed (each) |
| V2: `_at_depth` skips the root `.` key | an input at the root is the top-level row | 1 failed, 38 passed |
| V3: `absorb` overwrites a directory's `[cpu, count]` | shard walk, one element in every shard x3 | 3 failed, 36 passed |
| V4: `input_path` takes the last source token | in-process clang keys its first input | 1 failed, 38 passed |
| V6: no in-driver clang | in-process clang; driver with a child; shard walk x6 | 8 failed, 31 passed |
| a driver counted beside its `-cc1` child | driver with a child; shard walk x6 | 7 failed, 32 passed |
| a driver's `-MD` takes a value | in-process clang; shard walk x6 | 7 failed, 32 passed |
| root from every input (no tree) | a stray input moves no root | 1 failed, 38 passed |
| `absorb` drops the shards' unkeyed sums | shard walk; four worker-report equalities | 10 failed, 29 passed |
| `invariant_holds` skips `unkeyed` | invariant reads every part; unkeyed; stray; shard walk x6 | 9 failed, 30 passed |
| `SPLIT_SUBTREES_SHOWN` 3 -> 10 | the line names three subtrees | 1 failed, 38 passed |
| zero-CPU rows kept on the line | the line names three subtrees with CPU | 1 failed, 38 passed |
| the unattributed share never named | unkeyed; stray input | 2 failed, 37 passed |
| `(top level)` printed as `.` | an input at the root | 1 failed, 38 passed |

**Breaker find** (medium): with the spine on, `_join_entry` kept the spine's `cmd` and dropped the hook's `argv_cut`.
spine.c cuts a cmdline at 4095 bytes unmarked, so a 5 KiB compile line the hook saw whole (`argv=whole`) lost its
input path and filed `pathless`, and `unkeyed.argv_cut` read 0. `_join_entry` now copies `argv_cut` from the hook and
takes the hook's `cmd` when the hook did not cut it and it is longer than the spine's. Guards: a 5 KiB hook-whole argv
against a 4095-byte spine cut keys `llvm`; a hook `argv=cut` with a spine partner counts under `argv_cut`. Dropping the
`argv_cut` copy: 1 failed, 13 passed; keeping the spine `cmd`: 1 failed, 13 passed. Out of scope: spine.c's unmarked cut.
