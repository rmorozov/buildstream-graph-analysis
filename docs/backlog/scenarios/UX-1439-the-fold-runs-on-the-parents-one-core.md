# UX-1439: the fold runs on the parent's one core, because its sums depend on order

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-1436, UX-1437 | **Found by:** the round 177 architect, shaping the tail after [the tail audit](../../audits/perf-snapshot-tail-2026-11-29.md) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** test_the_fold_merges_from_sandbox_shards.py

## Motivation

After UX-1436 and UX-1437 the parent's one core still runs `Plane2Fold.add`
over every record: 49.6 s of the 103.9 s `Plane 2 report` row at 2M
processes on four cores (`190339bc`, the audit's log with its invocation
log). It could not split, for two reasons: three running float sums
depend on the order records arrive in, and several published orders are
"first seen". Ruslan, 2026-11-30: the report may be re-baselined once so
the fold can shard; after that the sharded report must equal the serial
(`workers=1`) report byte for byte, with sorted keys, for every shard
count 1-8, with and without an invocation log, and from one run to the
next.

## Decomposition

Input classes: an invocation log or none; relabelled sandboxes, two to one
element; a sandbox with no `inv` or `inv=none`; ppid chains, a recycled
pid; equal stamps across sandboxes; spine-led and hook-left entries on one
start; CPU samples or none; 1 to 8 shards, in workers or in process, a
worker that fails or never starts. Journey: `bga snapshot`'s `Plane 2
report` row.

## Decision

```text
Route:     shard by sandbox (the `inv` token; none or `inv=none` to shard 0), not pid, so every ppid chain and every (sandbox, pid) merge key is shard-local; each worker runs phase A (parse, pair, join, duration partials), hands back its partials, and once the parent sends `resolved` runs phase B (the fold, the configure and blocked-time finishes) and returns a partial Plane2Fold; the parent merges partials and runs the cross-element finishes; running float sums become integer nanoseconds, finish-time float sums math.fsum; each first-seen order is carried as the global (start_ts, kind, seq) key, the least winning
Rejected:  pid shards shipping configure/blocked rows to the parent (O(processes) rows re-sorted, two finishes serial); fsum for the running sums (every value held); canonical name tie-breaks (re-baselines every tie, not just the sums); signature digests in the partials (deferred, the shaping's 5 s unpickle trigger)
Files:     tools/bst_native_build_tracer.py; tests/unit/test_the_fold_merges_from_sandbox_shards.py; tests/fixtures/sandbox_shards/pre_rebaseline_report.json and report.json; tests/unit/test_the_records_parse_in_pid_shards.py; tests/unit/test_the_snapshot_walks_the_records_once.py; tests/unit/test_the_fold_reads_each_command_once.py; docs/audits/perf-snapshot-tail-2026-11-29.md; UX-1432's task file and the index row; tests/quality_reference.json and tests/quality_baseline.json (the file grew; three new S301/S603 lines of the pattern UX-1432 forced)
Guard:     test_the_fold_merges_from_sandbox_shards.py
```

## Required Fix

1. **Route by sandbox.** A START/END line goes to `crc32(inv) % shards`,
   read where the parser reads it (after `ts=` or `element=`); no `inv`,
   or `inv=none`, goes to shard 0, whose records pair and join on their
   element across elements.
2. **Two phases per worker.** Phase A parses, pairs and joins its shard
   and hands back the sandbox-duration partial and counts; the packed store
   stays in the worker. The parent correlates, resolves junction names and
   writes `resolved` beside the shards; phase B folds the store in merge
   order and returns a partial fold. A worker that fails or never starts is
   redone in process. Serial is one in-process shard through the same code
   and the same merge. The parent holds no records, and UX-1436's heap
   merge goes.
3. **Every accumulator merges.** Counters, sets, min/max and sorted outputs
   as they are; the configure walk and the blocked-time chains finish in the
   shard (per-element integers that sum); running float sums
   (`_BinaryCost` wall, `_RedundantOperations` durations) in integer
   nanoseconds; finish-time float sums over held values (`_concurrency_profile`,
   `_serial_fields`, `_serial_owners`) `math.fsum`; every first-seen order
   (elements, binaries, signatures, statuses, unclassified binaries,
   disagreements) by the least global key any shard noted.
4. **The re-baseline**, once, recorded in the audit with the new shas.
   `plane2/v3` stays: no key is added or removed.

## Out of Scope

The parse in C; the opens pass (already a worker, its `finish(resolved)` in
the parent); changing what any aggregate means; UX-1438's part vocabulary.

## Acceptance Test

On the audit's 2M log with its invocation log, four cores, interleaved pairs
against `190339bc`, readings taken in this container:

- `Plane 2 report` under 95 s (UX-1432's bar); the shaping expected 55-60 s.
- `json.dumps(report)`, as built and with sorted keys, is identical between
  `workers=1` and every shard count 2-8, with and without the invocation
  log, at 248,545 and 2M processes, and between two runs.
- `test_the_fold_merges_from_sandbox_shards.py` holds the same identity on a
  fixture where each merged dimension differs across shards, with a route
  clause, the merged opens coverage, the re-baseline's bounds and the serial
  report pinned exact; each of its mutations (a float running sum, first-seen
  per shard without the global key, routing by pid, folding before
  `resolved`, a dropped partial, a merge keeping one shard's value) reddens it.

## Outcome (round 178, 2026-11-30) — 🟢 Done: 72.6 / 75.4 s at 2M against UX-1432's 95 s; the shaping's 70 s missed

**Gap measured.** `190339bc`, the audit's 2M log (1,983,770 processes) with its
invocation log, four cores, `REPO=<tree> python3 step.py $S/big $S/p2m.log
report`; each run after a wait for no other track's benchmark and load < 1.5:
103.9 s alone (fold 49.6 s, parent CPU 52.9 s, VmHWM 980 MB); in pairs 121.0 /
129.0 s. At 248,545: 14.4 s alone, 17.2 / 16.6 s in pairs.

**Close measured.** The same pairs, interleaved:

```text
                     base 190339bc            UX-1439
2M report            121.0 / 129.0 s          84.6 / 83.8 s
  records | fold     62.2/69.8 | 54.9/55.1    57.7/60.6 | 23.7/19.8
  parent CPU         58.5 / 58.9 s            5.8 / 5.9 s
  VmHWM              980 MB                   647 MB
248,545 report       17.2 / 16.6 s            13.5 / 12.1 s
```

A staged probe at 2M: phase A ends 55.4-64.3 s per shard (421,822-552,466
records), phase B 11.8-14.8 s after; four partials of 27-34 MB unpickle in
0.08-0.10 s each, the merge 0.40 s, the finishes 1.50 s. The largest
sandbox shard holds 27.85% of the records (pid shards: 25.19%).

**Identity.** `ident.py` (`load_and_summarize` with `parallel_workers` forced),
sha256 of `json.dumps(report)` sorted-key / as built, the same for every shard
count 1-8 and a second 4-shard run (2M with the log, unpaired: 209.9 s serial,
79.7 / 71.2 s at four shards, 75.8 s at eight):

```text
248,545 with log   457aa26224673c64 / 65f9876b6e32bc91
248,545 without    357efdb8014aa64e / fc1dd27632374526
2M with log        3d130fe8824af3a0 / 358b439236cc23f1
2M without         c180bc68ca77cb78 / 0d3c837d3e754f1c
```

**The re-baseline.** Against `190339bc` at 248,545 (`rediff.py`): 2,690
`binary_cost.*.single_process_costs[].wall_s` (each at most 0.5 ns per summed
term; relative up to 1.1e-7, as the fixture's stamps are epoch-scale), 40
`redundant_operations[].total_duration_s` and 34 `.max_element_duration_s`
(relative up to 7.2e-11); nothing else. At 2M: 365, 40 and 40 of the same
(relative up to 3.0e-9 and 2.0e-11); nothing else. UX-1437's two pinned shas
moved `b8012b98f62fdd60` -> `83e4e78c3c0c633a`, `a05e1baca430f38c` ->
`d1f567707aa1ca32`: the sums, `by_cpu[].wall_s` at a rounding boundary
(33.1 -> 33.0), and `worst_element` where the exact sums now tie and the first
seen wins. The guard's fixture moves only the listed paths, ranked lists reordering
only among tied figures; its serial report is pinned exact in `report.json`.

**Mutations** (`mut3.py`, scratch: each alone, the guard's 19 tests at `-n 4`,
the file restored byte-identical; N* are the verifier's):

| mutation | failed |
|---|---|
| `_BinaryCost` wall / `_RedundantOperations` durations as float running sums | 10 / 8 |
| work lifetime / serial-owner seconds as running float sums | 15 / 8 |
| partials never rekeyed; first-seen not reordered; the last partial dropped | 15 / 15 / 15 |
| route by pid; the order key without kind | 16; 8 |
| the worker folds before `resolved` arrives | 1, the worker clause |
| a merge keeps the first shard's `example_cmd` (N2), peak RSS (N5), unclassified order (N6), wall start (N21); `requested_jobs` min (N10) | 15, 14, 15, 11; 15 |
| a merge drops a shard's exec chains (N8), unparented (N7), concurrency (N9), CPU / parallelism spans (N11 / N4); no status reorder (N3) | 15, 15, 15, 11 / 11; 9 |
| first keys not the least: configure (N23), CPU (N23b), binaries (N24); tie-break by key dropped (N1) | 15 each |
| opens `saw_spine` AND, not OR (N12) | 4: shard 1 of 6 holds no spine record |
| `inv=none` hashed (N13); the element-token check relaxed (N14) | 1 / 1, the route clause |
| `_ns` truncates / 10 ns (N15 / N16); `binaries` / `by_cpu` wall_s nudged before rounding (N17 / N18) | 3 / 3; 3 / 1 |
| `total_duration_s` x(1+5e-10) (N19); `worst_element` tie to last seen (N20) | 2; 3, the pinned report |
| `sum()`, not `math.fsum` (M8, M9) | green, equivalent: Python 3.12+'s `sum` of floats is compensated |
| sandbox durations not merged (N22) | green, equivalent: `Plane2Fold.sandboxes` has no reader, here or at `190339bc` |

**Deviation.** The shaping expected 55-60 s; phase A is 58-61 s alone, each
worker reading the whole 3.75 GB log, and the sandbox shards are less even than
the pid ones. "Sends `resolved` at once" is: right after phase A, with no
correlation to wait for, on the one code path. Parts keep their names: `records`
is phase A with the largest shard's share, `fold` is phase B, the merge and
the finishes, noting its `workers`. Phase A's tuple carries any further
per-shard object to the parent (`FoldShards.extras`), for UX-1440's reads.
Not measured: 1M (no invocation log on this host) and the `--distinct` log.
The other track's benchmarks shared the host; each run waited for a quiet one.

**Close (combined reading, `670810d6`).** 72.6 / 75.4 s at 2M with the log, under the 95 s bar; `test_the_fold_merges_from_sandbox_shards.py` 19 of 19.

## Review of #358 (2026-12-01)

**`resolved.pickle` unwritable.** ENOSPC on opening it raised out of
`load_and_summarize` with both workers parsed. `FoldShards.fold` now catches the
`OSError`, sends each waiting worker an empty path (it exits 1), and redoes its
shard in process, as for a phase-B failure.
`test_an_unwritable_shared_file_releases_the_workers_and_folds_their_shards_here`:
two real workers, serial report byte for byte, every worker exited before `close`.

| mutation | failed |
|---|---|
| `pool.share` unguarded | 1: `OSError: [Errno 28]` |
| released but not waited for: `pool.result` skipped when unpublished | 1: `[[0, None, None]]`, killed at close |

**One dominant sandbox.** Sandbox routing put all of a one-sandbox trace in one
shard while every worker scanned the file: the review's 70 MB, 80,000-pid shape
went 1.90 -> 2.45 s. `parallel_workers` now samples 64 x 64 KiB windows and
stays serial when one shard would hold more than 2/3 of the STARTs
(`PARALLEL_PARSE_MAX_SHARE`, beside UX-1432's 64 MiB threshold; ~8 ms warm, 19-29 ms
cold; a gzipped log keeps its shards). Six interleaved runs, medians: skew base
2.616 / head 3.302 / fix 2.489 s; p250k base 19.284 / fix 10.089 s; p2m fix
67.729 s once. Shas unchanged: `c88b6c1920fc8484`, `457aa26224673c64`,
`3d130fe8824af3a0`. Readings and the threshold's three points: the audit's
"The skewed case". `TestADominantSandboxParsesSerially`, whole-file and windowed:

| mutation | failed |
|---|---|
| the share check never applies | 2: no serial path, `pools` non-empty |
| `PARALLEL_PARSE_MAX_SHARE` 0 / 1 | 2, the many-sandbox clause / 2, the one-sandbox clause |
| every window read from offset 0 | 1: the in-turn log, windowed |

**A compressed dominant sandbox (second review, 2026-12-01).** The sample reads
0.0 for a gzip, so a one-sandbox `plane2.log.gz` over 64 MiB still started four
workers: 2.159 s at base, 2.816 s at head in the review. A gzipped log that
qualifies for workers is now inflated once into the shard scratch
(`_Workers.inflate`), sampled there, and read from there by every worker, the
opens worker and the fallbacks. Readings, from the audit's "Compressed" section:
skewgz base 3.254 / head 4.210 / fix 3.130 s (medians of 5); p1m.gz 72.1 /
36.8 / 34.5 s; p2m.gz 147.3 / 72.0 / 67.7 s; shas unchanged. Head serial is not
slower than base serial: both take 10.98 s under cProfile. Base was pid-sharded.
`TestAGzippedLogIsInflatedOnceAndSampled`:

| mutation | failed |
|---|---|
| `inflate` returns None | 2: a worker on the `.gz`, both clauses |
| the inflated copy not re-sampled | 1: the one-sandbox clause starts `opens` |
| workers handed the `.gz`, not the copy | 1: the many-sandbox clause |
| an `OSError` from inflating not caught | 1: `[Errno 28]` |
