# UX-1808: recc's potential, hit rate and preprocess overhead are not read per element, so its saving is a guess

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1970` | **Found by:** Ruslan's element-splitting thread, 2026-12-05 ([graph-narrowing.md](../../design/graph-narrowing.md); prototype in /mnt/project-files/element-splitting-2026-12-05/) | **Serves:** R1, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`UX-680` prices compiler offload (compiles moved out of the sandbox). A recc in cache-only mode is a different saving: a hit skips the compile but still runs `compiler -M`, and a miss pays both, so it nets out only above a hit rate. recc writes `recc.action_cache_hit` and `recc.action_cache_miss` to `RECC_METRICS_FILE` when `RECC_ENABLE_METRICS` is set; the file must land where the capture collects from the sandbox. Plane 2 already sees the `-M` and compiler processes. Before anyone stages recc, the potential is readable without it: compiler-proper CPU share (`UX-1573`) times the element's re-key rate (`UX-1800`).

## Decomposition

Surfaces: the capture's sandbox collection; the Plane 2 process reader (recc as the parent of a compiler); a per-element recc table. Input classes: recc absent; recc with metrics off; hits and misses mixed; `RECC_CACHE_ONLY` unset (see `UX-1813`); a C element and a C++ element.

## Required Fix

Per element where recc ran: from the process tree, invocations, deps runs, local compile runs, `m_only` (a deps
run and no compile run), and the CPU of the deps runs and of the compile runs; from recc's metrics, hits, misses,
`execute_local`, `execute_remote`, `compiler_deps` ms and unparsed lines; and the compile CPU the hits avoided,
hits × the element's compile CPU per local compile run. The block is absent, not zero, when recc did not run; its
metrics half is absent when metrics were off. The potential column (compiler-proper CPU × re-key rate) waits for
`UX-1800` (owner decision 2026-12-06: decoupled).

## Out of Scope

Deploying recc. A shared action cache.

## Acceptance Test

A synthetic Plane 2 fixture with a recc parent, deps-run drivers, compile-run drivers and a metrics file of 3 hits
and 1 miss reads 3 hits, 1 miss, a deps CPU above zero and avoided = 3 × the miss's compile CPU; with recc absent
there is no block, with metrics off only the tree half. A mutation classing every recc child driver as a compile run
reddens it. On UX-1970's capture the cold arm reads misses = invocations and the warm arm hits = invocations. The
real hit rate is `UX-1812`'s owner reading.


## Decision

Block shape, fixed now so `UX-1813` codes against it: `recc: {invocations, deps_runs, compile_runs, m_only,
deps_cpu_us, compile_cpu_us, avoided_cpu_us, metrics: {hits, misses, execute_local, execute_remote,
compiler_deps_ms, unparsed_lines} | null}`.
The fold is `tools/native_trace/recc_cost.py`, registered in `Plane2Fold` beside `SubtreeCost`: compact tuples for
recc, compiler drivers, cc1/cc1plus and as, ancestry resolved in `finish` the way `SubtreeCost` resolves drivers,
because pid shards split a recc from its children. A recc child driver with a bare `-M`/`-MM` is a deps run; any
other child driver is a compile run; a run's CPU is the whole subtree under that driver. When the sandbox env
carries `RECC_ENABLE_METRICS`, the shim sets `RECC_METRICS_FILE=/tmp/.bst-native-trace/recc-<invocation>.statsd`
(the capture's path wins); at capture end the tracer reads `bind_dir/recc-*.statsd` and attributes each file
through `resolved`. Counter lines are summed. Rejected: reading records in `bga/` (UX-297, analysis reads
aggregates); classing by `-E` without recc ancestry (a project's own `gcc -M` would count); injecting the path into
every sandbox (an env var shows in the build's output); a project-set path.
Files: tools/native_trace/recc_cost.py
    tools/bst_native_build_tracer.py
    tools/native_trace/bwrap_shim.py
    bga/plane2.py
    bga/correlate.py
    bga/schemas.py
    tests/unit/test_recc_hits_and_misses_are_read_per_element.py
    tests/unit/test_the_recc_fold_conserves_cpu_in_any_shard_split.py
Proof: "is this driver recc's?" - its (sandbox, ppid) equals recc's (sandbox, pid) and its start lies inside
recc's [start, end]; only the hook's records write that state, and the window refuses a reused pid. "Is this
compiler CPU recc's?" - its parent is such a driver, same window rule. "Whose metrics line is this?" - the file's
invocation id, which only the shim names, mapped by `resolved`; an unmapped file goes to `unattributed`, never
guessed. "Was a block lost?" - `m_only - hits` against `execute_remote` and `compile_runs` against
`execute_local`, the disagreement published. Readings §4: 8 parallel recc write one 368-byte `write()` each on an
O_APPEND fd, 88 lines = 8 × 11, so whole blocks arrive on a local filesystem. Mutations: class every recc child as
a compile run; drop the window check (the pid-reuse seed reds).
Size: 480
Invariant: for any split into N pid shards and any record order, with a reused pid, a missing recc exec and a shard
boundary between a recc and its child injected: per element deps_cpu + compile_cpu + outside_cpu equals the
compiler-family CPU, and invocations == m_only + with_compile + neither. For any interleave of whole blocks plus a
torn last line and an ENOSPC-cut block: hits + misses == the whole counter lines, and the torn line counts in
`unparsed_lines`. Seeded walk, 200 seeds, in the second test file.
Inputs: recc absent; metrics off; hits and misses mixed; `RECC_CACHE_ONLY` unset (`execute_remote`); C (cc1) and
C++ (cc1plus); CMake's `-MD -MF` compile; a non-recc `gcc -M`.
Class: product.
