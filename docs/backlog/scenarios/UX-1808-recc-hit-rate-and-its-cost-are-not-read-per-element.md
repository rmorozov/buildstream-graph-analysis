# UX-1808: recc's potential, hit rate and preprocess overhead are not read per element, so its saving is a guess

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1970` | **Found by:** Ruslan's element-splitting thread, 2026-12-05 ([graph-narrowing.md](../../design/graph-narrowing.md); prototype in /mnt/project-files/element-splitting-2026-12-05/) | **Serves:** R1, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `test_recc_hits_and_misses_are_read_per_element.py`, `test_the_recc_fold_conserves_cpu_in_any_shard_split.py`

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
deps_cpu_us, compile_cpu_us, avoided_cpu_us, recc_cpu_us, passthrough, passthrough_cpu_us,
metrics: {hits, misses, execute_local, execute_remote, compiler_deps_ms, unparsed_lines} | null, metrics_reason}`.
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
Amended after the design pass (`## Attacks`), the mechanism kept:

- Shim (1): never add a destination. Redirect `RECC_METRICS_FILE` into the bind dir only when the sandbox env already
  sets it and sets no `RECC_METRICS_UDP_SERVER`; otherwise `metrics: null` with `metrics_reason`
  (`off`, `stderr`, `udp`, `unattributed`). A `recc.conf` the shim cannot see is a residual named in the guide.
- Identity (2, 11): recc is the exec target after unwrapping `ld*.so* [--library-path|--argv0|--preload|--audit X]...
  prog`; every direct child of recc is a run, whatever the driver's name.
- Classing (3, 5): per invocation by its children: deps run = a child whose cc1/cc1plus child carries `-E` (`-M` the
  second witness); [deps, compile] a local miss, [deps] a hit or remote, one child and no deps run `passthrough`
  (count and CPU of its own, never `execute_local`).
- Files (6, 7): the name carries a per-sandbox nonce (shim pid + CLOCK_REALTIME ns) recorded in `invocations.jsonl`;
  invocation -> element from the fold's own records, `resolved` overriding.
- Parse (8, 9): strip `,tags` before `:`; resync each line on its last `recc.`.
- Cost (10): `recc_cpu_us` (recc itself, its shim and loader) joins the block and the conservation sum.
- Pid reuse (4): an open recc ends at its pid's next START; the (sandbox, pid, starttime) key is UX-1971.
- Walk (13): shards route by `inv=`, so the seeded walk injects the `inv=none` merge instead of a shard split; (12)
  the disagreement line names the `RECC_*` keys in the sandbox env.
Inputs (added): `CC="recc gcc"` conftests (link passthrough); recc via nix ld.so `--argv0`; an argv cut at 8 KB; a
tagged statsd line; a UDP server in the env; a cut block glued to the next.
Size: 620
Invariant: for any split into N pid shards and any record order, with a reused pid, a missing recc exec and a shard
boundary between a recc and its child injected: per element deps_cpu + compile_cpu + outside_cpu equals the
compiler-family CPU, and invocations == m_only + with_compile + neither. For any interleave of whole blocks plus a
torn last line and an ENOSPC-cut block: hits + misses == the whole counter lines, and the torn line counts in
`unparsed_lines`. Seeded walk, 200 seeds, in the second test file.
Inputs: recc absent; metrics off; hits and misses mixed; `RECC_CACHE_ONLY` unset (`execute_remote`); C (cc1) and
C++ (cc1plus); CMake's `-MD -MF` compile; a non-recc `gcc -M`.
Class: product.

## Attacks

Design pass (`UX-1904`), 7bfcaaa5e. Reproduced: recc 1.4.7 (/tmp/recc-stage) under the built `hook.c`, read by
`load_records`. new Highs: 3.

1. **High · failed write · reproduced** - breaks "the shim sets `RECC_METRICS_FILE` (the capture's path wins)". recc
   refuses a file beside UDP: `RECC_METRICS_UDP_SERVER=127.0.0.1:8125` + `RECC_METRICS_FILE=x` exits 100 ("either
   set RECC_METRICS_FILE or RECC_METRICS_UDP_SERVER, but not both"), no object; rc 100 too with UDP in a `recc.conf`
   (`RECC_CONFIG_DIRECTORY`, `~/.recc`, `<prefix>/../etc/recc`) the shim cannot see, and for an unopenable path.
   With `ENABLE` alone the block goes to stderr (8 lines), so injecting strips it from `bst artifact log`; a step
   reading the project's path literally fails. Change: never add a destination - redirect only when the sandbox env
   already sets `RECC_METRICS_FILE` and no UDP server, else `metrics: null` with a reason (`stderr`, `udp`).
2. **High · identity · reproduced** - breaks "is this driver recc's?": no record is named recc. Staged by
   `nix_toolchain.run_prefix` (UX-1970's `recc.bst`), recc is `sh recc` exec'ing `ld-linux-x86-64.so.2
   --library-path <3.5 KB> --argv0 recc …/bin/recc gcc …`; the pairer fuses both STARTs into one record whose
   binary is `ld-linux-x86-64.so.2`, so the acceptance capture reads recc absent. Change: recc is the exec target,
   `ld*.so* [--library-path|--argv0|--preload|--audit X]… prog` unwrapped; guard input that record verbatim.
3. **High · mode · reproduced** - breaks "any other child driver is a compile run" and "was a block lost?". A
   non-compile runs as one child with a 2-line block, `recc.execute_local_no_action_result`, no hit or miss. `recc
   gcc m.c -o prog` (each autotools conftest under `CC="recc gcc"`) classes compile with collect2 1373 + ld 15701 µs
   beside cc1 10350; `recc gcc -M a.c` is a deps run, so `m_only - hits = 1` reads remote or lost; `-E` is a compile;
   avoided absorbs links. Change: class an invocation by its children - [deps, driver] local, [deps] hit or remote,
   one child with no recc-made deps run `passthrough` with its own count and CPU, its metric never `execute_local`.
4. **Medium · identity · pre-existing · reproduced** - breaks "the window refuses a reused pid". The pairer fuses a
   START with no END into its (inv, pid)'s next START as an exec: recc pid 50 at t=1 (killed), `sh` pid 50 at
   t=100-110 → one record [1, 110], cmd `sh`, recc lost; the other order makes recc span a foreign shell's children.
   No-END records are common (`_exit` wrappers); reuse needs a sandbox past pid_max (32768 here). Change: key on
   (sandbox, pid, starttime), `/proc/self/stat` field 22, constant across exec; meanwhile an open recc ends at its
   pid's next START. Guard input: that 7-line log through `load_records`, not synthetic records.
5. **Medium · capacity · reproduced** - breaks "a bare `-M`/`-MM` is a deps run". recc appends `-M` last; an 18,450 B
   `-I` list cut every driver line at 8189 bytes, `-M` gone, deps run classed compile; cc1's `-E`, its first word,
   survived. Change: a deps run is a driver whose cc1/cc1plus child has `-E` (readings §2), `-M` a second witness.
6. **Medium · identity · pre-existing · reproduced** - breaks "the file's invocation id, which only the shim names".
   The id is the shim's pid; a host pid came back after 59,122 forks (37.6 s), so two time-disjoint sandboxes of a
   127k-process build can append to one `recc-<id>.statsd`, summed into whichever element `resolved` names last.
   Change: a per-sandbox nonce (pid + CLOCK_REALTIME ns) in the name, recorded in `invocations.jsonl`.
7. **Medium · mode · reasoned** - breaks "mapped by `resolved`; an unmapped file goes to `unattributed`". `resolved`
   is empty without a Plane 1 log (`_correlates`) and `partial` clears it; the tree half reads `element=`, so each
   element shows `metrics: null` - "off" - beside an unattributed file. Change: inv → element from the fold's own
   records, `resolved` overriding; an unattributed null is labelled apart from off.
8. **Medium · mode · reproduced** - breaks the counter parse: `RECC_METRICS_TAG_host=box`, any `RECC_STATSD_FORMAT` or
   none, writes `recc.action_cache_hit,host=box:1|c`; a name match reads 0 hits. Change: strip `,tags` before `:`.
9. **Medium · failed write · reproduced** - breaks the Invariant's ENOSPC case. On `/dev/full` recc's one `write(…,
   222)` is ENOSPC, rc 0, the object built, the block gone, no retry. A short write leaves a cut block with no newline,
   so the next block's first line - its hit or miss - glues on (`…action_cache_mirecc.action_cache_hit:1|c`) and is
   lost to `unparsed_lines`. Change: resync each line on its last `recc.`; the walk glues a cut block to the next.
10. **Medium · mode · reproduced** - breaks Motivation's "nets out only above a hit rate": recc's own CPU is no field.
   recc itself took 45.6-59.6 ms per hit against a 7.7-9.2 ms deps run, 57.8 ms against a 19.0 ms compile on a
   miss. Change: `recc_cpu_us` in the block and in the conservation sum.
11. **Low · identity · reasoned** - CMake hands the launcher `/usr/bin/cc`; drivers are also `c++`, triplet names and
   `toolchain_params` sh shims, and `SubtreeCost.add` keeps no gcc driver. Change: each direct child of recc is a run.
12. **Low · mode · reasoned** - `RECC_DEPS_OVERRIDE`, `RECC_COMPILATION_DATABASE`, `RECC_RUNNER_COMMAND`,
   `RECC_LINK`, `RECC_VERIFY` reshape the tree. Change: the disagreement names the `RECC_*` keys in the sandbox env.
13. **Low · scale · reasoned** - "a shard boundary between a recc and its child" cannot occur: `_route` shards by
   `inv=`. The real merge is `invocation or element` for `inv=none`. Change: the walk injects that case instead.

Held: CMake `-MD -MF` (deps run `gcc -c a.c -M`, compile keeps `-MD -MF a.d`); a non-recc `gcc -M`; 8 writers.

## Outcome

**Gap measured.** `git grep -c recc 6d1467213 -- tools/bst_native_build_tracer.py tools/native_trace bga/plane2.py`
prints nothing: no reader of recc's tree or statsd file. The breaker's real hook logs read recc absent: recc is the
fused record `ld-linux-x86-64.so.2 --library-path .. --argv0 recc .../recc gcc ...`.

**Close measured.** `PYTHONPATH=. python3 show.py` over `tests/fixtures/recc_logs/*.trace` through `load_records`:

```text
t1 (a miss)   invocations 1 deps_runs 1 compile_runs 1 m_only 0 deps_cpu_us 7665 compile_cpu_us 18982 recc_cpu_us 57813
t3 (4 modes)  invocations 4 deps_runs 2 compile_runs 1 m_only 1 passthrough 2 passthrough_cpu_us 40745 recc_cpu_us 198755
t5 (3 hits)   invocations 3 deps_runs 3 compile_runs 0 m_only 3 deps_cpu_us 25057
```

`parse_statsd` over the real files `/tmp/recc-stage/m{1,2,A,E,P}.txt`: m1 1 miss 1 local; m2 1 hit; mA 3 hits 2
misses 2 local; mE 1 miss 1 remote; mP (88 lines) 8 misses 8 local; `unparsed_lines` 0 in all five. Both guard files:
`python3 -m pytest -q`, 3 walks x 200 seeds plus 46 cases, all green.

The block is `report["recc"] = {element: block}` (UX-1813's seam), beside `recc_metrics_unattributed` (counters of a
file no row claims); both are absent where recc left nothing. Redirecting `RECC_METRICS_FILE` into the bind is
opt-in (`--recc-metrics redirect`, default `off`, on `bga capture run` and `bga snapshot`); the shim then writes
`recc_nonce` into its row and copy-out writes `<invocations>.recc-metrics.jsonl`, atomically.

**Mutation table** (`mutate.py`, both guard files, the first red kept; 44 mutations, all red). Original lane:
every child a compile run; window dropped; `end_bound_ts` ignored; no loader unwrap; no passthrough; deps by `-M`
only; deps without `-E`; tags not stripped; leftmost resync; glued prefix dropped; digest lines unparsed; recc CPU
left out; owners ignore the fold; `resolved` not overriding; stale sidecar kept; `absorb` drops a shard; odd-named
child no run; avoided counts misses; disagreement drops `RECC_*`; any process is recc; files keyed by shim pid; UDP
beside a file; a destination added; nonce is the pid; injection before BuildStream's setenv; regular-file opener.

**Review fixes (breaker pass 1).**


| Fix | Restores | Guard | Mutation (red) |
|---|---|---|---|
| redirect opt-in, `--recc-metrics` | the capture does not change the build | `test_a_default_capture_leaves_the_builds_recc_metrics_file_unchanged` (real shim, fake bwrap) | redirect on by default; the flag ignored (`set_redirect`) |
| deps witness: trailing `-M`, `clang -cc1 -E` | a deps run is read whatever compiles in-process | `clang.trace` (real hook trace); `..._clang_cc1_child_with_dash_e_...` | no trailing-`-M` witness; `clang -cc1` no compiler proper |
| `name[,tags]:value`, resync on the rightmost known `recc.<metric>` | a tag value moves no counter | real recc output with `host=recc.ci` and `srv=cas:8980` | resync on any `recc.`; tags exclude `:` |
| a recc over a recc is a wrapper | one invocation is counted once, its CPU kept | `nx.trace` (non-exec `sh recc`) | wrapper counted as an invocation |
| file -> element by the row's nonce, `dir_tag` where a shim pid repeats | each file reaches its own element | `collide.trace`, two rows one pid | owner by shim pid alone |
| iterative parse, line and read bounds | a hostile file costs a count, not the fold | 3000 glued fragments; a 1000-char read bound | no line bound; no read bound |
| sidecar by rename, `iter_jsonl_rows`, guarded copy-out | a full disk or a torn line costs only the metrics half | write killed on the 2nd row keeps the 1st sidecar; torn tail | written in place; strict read; unguarded copy-out |
| no row says `off`, `not-collected` | `off` is the shim's own word | `test_with_no_invocation_log_the_reason_is_not_collected_never_off` | no row reads `off`; a redirected row reads `not-collected` |
| a foreign file only in `recc_metrics_unattributed` | one element's reason is its own sandboxes' | `test_a_foreign_file_is_unattributed_and_...` | unclaimed file dropped |
| `--glibc-hwcaps-*` take values; a cut loader keeps its `--argv0` | recc is found behind any loader option | `test_the_loader_is_unwrapped_for_each_of_its_options` | hwcaps value dropped; cut loader forgets argv0 |

**Deviations.** `metrics_reason` is the disagreement sentence when tree and metrics disagree, `None` when they
agree. Reasons: `not-collected` (not redirected, or no row), `off`, `stderr`, `udp`, `missing` (redirected, none
arrived); `unattributed` is no per-element reason now. `avoided_cpu_us` is null with no compile run to price it
(UX-1812 reads the cold arm). Residuals: a same-parent pid reuse is fused by the pairer (UX-1971); two torn
fragments with no `recc.` between them read as one unparsed line; an odd-named direct child is a run only where its
recc folded first (start order; `_route` shards by `inv=`); `recc.conf` the shim cannot see; a metric name of three
dotted segments is unparsed. The Acceptance's live check on UX-1970's capture is the integrator's.
Surfaces: declared `bga/correlate.py` and `bga/schemas.py` untouched (the report key is a terminal block, `plane2.DESTINATIONS`); undeclared and touched: `bga/disclosure.py`, `tests/fixtures/recc_logs/`, `tools/bga_snapshot.py` (the flag), the bind-path and destination guards, `tests/quality_reference.json`.

**Breaker pass 2** (code, on `bca660955`, the pass-1 fixes): 0 new Highs. One Medium, answered in `eef54d03f`: the
`--recc-metrics` help and doc now name that the flag moves the build's own metrics file. The rest are filed as
UX-1972..UX-1976.

**Live check** (verifier, `examples/19`, 257 units, lane head `63b314e48`, the head pass 1 attacked; readings §5):

```text
cold giant.bst   invocations 257  misses 257  deps CPU 3.16 s  compile CPU 28.35 s  recc CPU 11.7 s
warm giant.bst   invocations 257  hits 257    deps CPU 3.28 s                       recc CPU 11.1 s
```
