# UX-2440: sandbox-layer CPU is outside every element, and the page is silent

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-1860 | **Found by:** UX-2371's reading (bga-bench run 50503098503) and UX-1860's re-read, 2026-12-21 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** test_the_sandbox_daemons_cpu_is_named.py

## Motivation

`buildbox-fuse` serves every write a sandboxed build makes, outside every element's process tree. On `13-mixed-graph`
it burned 17.8 s at 2 builders and 39.5 s at 8 on CodSpeed x64 (run 50503098503), and ~1.25 s per narrow element on
this container (`generate.sh`'s 43,402 one-line writes: 0.14 s outside the sandbox, 1.1-1.2 s of `sh` plus the
daemon's share inside it). UX-1860 now counts the `sh`; the daemon's CPU is host CPU bga charges to nobody, and the
page does not say so.

## Decomposition

surfaces: `tools/bst_native_build_tracer.py` (per-element CPU), the capture's sampler inputs, the page's CPU section
inputs: a FUSE-backed write storm, `buildbox-fuse` and `buildbox-casd` outside every element, a capture with no sampler
journey: the capture journey's per-element CPU; extends `UX-2371`
gap: sandbox-layer CPU is real host CPU that no element's measured CPU holds

## Decision

Amended:   (v3, session-written after breaker pass 2: 1 new High, a 1 s find interval that never saw a short casd.
           Finds now run on every read while a walk is cheap; no new route.)
           (v2, after pass 1: 3 new Highs.) casd's cutime is published as what was *not* read, never as a total.
Route:     a new leaf, `tools/sandbox_daemons.py`, reads each known daemon's own utime+stime from `/proc/<pid>/stat`
           every 0.1 s, on a thread entered after `ElementCpuSampler`. New daemons are found by a walk down from the
           tracer's own pid on every read while a walk takes under 10 ms, else at ten times its cost; casd's children
           are listed on every read. A long walk stretches the finds, never the reads. The walk never enters a process whose comm starts with `buildbox-run` or `bwrap`, and skips
           the show beside bst (bga's own cost). A daemon once seen is re-read by (pid, start) without the walk, so
           one whose bst died is kept. One row per process goes to the `--cpu-samples` file, through the element
           sampler's own `_write` (its handle, now under a lock), when the process is gone and once at teardown; the
           reader keeps the largest row per (pid, start). The thread alone owns the state: it takes the final read
           and writes the last rows when told to stop, and `__exit__` only joins it, with a bound. A join that expires
           leaves no closing row, and the report then says "final read not taken".
           The bwrap shim adds `view`, the basename of its `--bind <dir> /` (or `--ro-bind`) source, to its
           invocation row. `buildbox-fuse`'s last argument is the same directory, so a fuse joins one sandbox and so
           one element: `resolved` first, then the row's own `dir_tag`, the CPU windows' own order.
           The report gains `cpu_time.sandbox_daemons` = {available, reason, cpu_us, casd_cpu_us, fuse_cpu_us,
           unattributed_fuse_cpu_us, unread_us, fuse_views, sandboxes, daemon_reads, mean_gap_us, longest_gap_us,
           longest_find_gap_us, read_faults, per_element: {element: {fuse_cpu_us, views}}}. The map is its own because an element with only static
           processes has no `cpu_time.per_element` entry. `total_cpu_us`, `cpu_us` and `cores_busy` do not move.
           `unread_us` is casd's reaped CPU less the last own reading of its fuses gone before that read, and only
           those, so it holds every CPU no figure does: fuses shorter than a read, their tails, a fuse under another
           name, a fuse's own children, and any nested buildbox-run. It is said as "up to".
           The page says it in the CPU section's sentence ("The sandbox daemons spent 7.4 s more, outside every
           element, and up to 0.1 s more was not read.", or "The sandbox daemons' CPU was not measured.") and as a
           card and join row, `fuse_cpu_us`, under "CPU burned". No fuse seen, or fuses that all read under one clock
           tick, says so and publishes null, never 0; an element whose fuse read under one tick has no row. casd's own CPU is never given to an
           element: one casd serves the whole session.
Rejected:  casd's cutime as the fuse total: casd also reaps the buildbox-run it starts for nested actions (UX-1813),
             whose compiles are already traced (a double count);
           the 2 s tick of the tracer's two samplers: it misses up to 1.76 s of 7.46 s (R2);
           a `buildbox-fuse` shim that wait4s the real one: exact, but it puts bga in the daemon's signal and unmount
             path, where a fault hangs a sandbox. An instrument only watches;
           an LD_PRELOAD in the daemon, taskstats, a cgroup per daemon: each needs a dynamic build, root or delegation;
           a second handle on the samples file: 86 of 200 rows survived (attack 2);
           adding fuse CPU into `cpu_us` or `cores_busy`: it changes what every published figure means. UX-2630;
           a residual "host CPU nobody owns": host busy also holds other users' work.
Files:     tools/sandbox_daemons.py
           tools/bst_native_build_tracer.py
           tools/native_trace/bwrap_shim.py
           bga/schemas.py
           bga/correlate.py
           bga/disclosure.py
           bga/viewer/sections.js
           bga/viewer/element.js
           tests/unit/test_the_sandbox_daemons_cpu_is_named.py
Size:      ~260 product lines (sampler and reader ~160, tracer and shim ~50, schema, join and page ~50), ~320 of tests
Guard:     tests/unit/test_the_sandbox_daemons_cpu_is_named.py - real processes named buildbox-casd and buildbox-fuse
           under a fake bst, each burning a known CPU. Read: both, to a period plus a tick; both again after the fake
           bst is SIGKILLed. Not read: a fuse beside the tree, one under `bwrap` or `buildbox-run-bubblewrap`, the
           show's. Twenty 0.03 s fuses: read plus unread covers the truth. EMFILE for eight failed reads: one row counted. Two
           views reach two elements, one of them with no traced process; an unknown and an empty view join none. No
           casd, no samples file and a thread that cannot start each say why, never 0. Two writers: every row lands. Six
           0.6 s casds in turn: six seen. A `/proc` read stuck for 5 s: teardown returns within its bound.
           A bst-lane cell runs the write storm for real
Mutation:  each reddens its clause: drop the prune, or make it an exact comm; drop the show's skip; re-find instead of
           re-read (the killed bst); find every 1 s (six short casds in turn); treat any OSError as gone; sum rows instead of the maximum; drop `unread_us`, or
           subtract every child from it; drop the second look at the children; join by order, or on ""; publish 0 for no casd or no fuse; drop the teardown read; drop the write lock
Class:     product
Invariant: a daemon's CPU is counted once and in one place: `cpu_us` = casd_cpu_us + fuse_cpu_us, fuse_cpu_us =
           the per-element sum + unattributed, no process under a sandbox is in either, and what casd reaped unread
           is said in `unread_us`. A sampler fault never changes the build: every read is best-effort, the state,
           the final read and the last rows have one owner, the thread, and it is joined with a bound
Proof:     "is this daemon the build's?" - its parent chain from the tracer's pid when it is first seen; only the
             kernel changes ppid, when a parent dies, and a process once seen is kept by (pid, start).
           "is this the same process?" - (pid, start), from the same stat line as the CPU it keys; unique unless the
             pid space wraps within one 10 ms clock tick. The show is skipped by the same pair, never by bare pid.
           "is it gone?" - only ENOENT, ESRCH or another start says so; any other error is an unread tick.
           "which sandbox does this fuse serve?" - the staging directory in its own argv, equal to the bind source in
             bwrap's; casd makes it with mkdtemp, one per StageTree. A view that is empty or names two elements joins
             none.
           "how much did it use?" - its own utime+stime, monotone in its lifetime: a lower bound per process.
           "how much was missed?" - casd's cutime, which the kernel raises before a reaped pid leaves /proc. The fuses
             are read, then casd, then the fuses again: one that left in between is marked gone and casd is read
             again. So a fuse is in its own figure or in `unread_us`, never both. In neither: what casd reaps after its
             last read (one gap, times the cores its fuses hold) and a casd that lived between two finds. Both gaps
             are published, and `sandboxes` less `fuse_views` counts the sandboxes with no fuse seen
Split:     one track, sonnet high per dev_track_model.py, after lane T (round 241) lands: both edit the `with` that
           enters the samplers in `run_traced_build`, and T's held span is what keeps an interrupt out of this
           `__exit__`. UX-2283 (round 243) adds keys to `per_element` entries; this row adds none there
Question:  none

### Readings (this container, 4 vCPU, BuildStream 2.8.1, buildbox from its wheel; scripts in `/mnt/project-files/daemon-cpu-round-246/`)

A toy project: `storm-N` writes 60,000 lines one `printf` at a time, `spin-N` only computes. Truth is `wait4`'s rusage,
from a wrapper around the real `buildbox-casd` and `buildbox-fuse` (`w.c`); no product code uses it.

- **R1, the size** (`bga capture run`, 2 builders, 4 storms + 2 spins): traced 25.82 s, daemons 6.99 s (27% on top).
  A storm element reads 1.74-1.82 s of its own and its fuse 1.68-1.72 s; a spin's fuse is 0.01 s. The storm's wall is
  3.72-3.81 s, so `cores_busy` 0.47-0.48 is a writer taking turns with its fuse, not a wait on something else.
- **R2, the period** (one build sampled at 0.05 s, re-read at each period from 300 random phases; casd's tree is
  7.46 s): missed at 0.1 s 0.03-0.06 s, at 0.25 s 0.03-0.17 s, at 1 s up to 0.85 s, at 2 s up to 1.76 s.
- **R3, direct readings at 0.1 s** (4 storms, two runs): fuse 6.02 of 6.15 s and 6.17 of 6.27 s, 2.1% and 1.6% short; at
  0.25 s with 0.4-0.7 s per fuse, 1.93 of 2.15 s, 10% short. A tick costs 0.6-1.1 ms with
  2 builders. The whole sampler is R7.
- **R4, the view join**: 4 of 4 fuses reached their elements under a wrapper command, 4 of 4 twice at 2 builders and 2 of
  2 under `--jobserver auto`; unattributed 0 each time.
- **R5, the scope**: a second `bst build` in another cache, running beside, added nothing. The wrapper command's `bst`
  runs in its own session and was read. The show beside bst added its casd (0.01 s): hence the skip.
- **R6, no fuse**: `BUILDBOX_STAGER=copy-or-link` reads fuse 0 s for 0 views, casd 0.04 s. The same four storms take
  1.09-1.16 s of wall instead of 7.94-8.11 s: UX-2631.
- **R7, v3 on the breaker's inputs** (`sandbox_daemons_v3.py`, real casd and fuse; read + unread seconds): four storms
  7.15 + 0.11; 24 elements of 1,500 writes at 4 builders 0.24 + 0.41, 24 of 24 views; six `bst build` in turn 0.19 +
  0.10, 6 of 6 (v2 saw 2). Synthetic daemons against a known CPU: bst killed 1.98 + 0.02 and 1.95 + 0.04 of 2.0; renamed
  fuse none + 1.49 of 1.5; 60 fuses of 0.05 s 0.60 + 2.42 of 3.0; 1,000 descendants 2.32 + 3.69 of 6.0; EMFILE 0.99 + 0
  of 1.0; the forced pause between a fuse's read and casd's 0.99 + 0 of 1.0. 1.4-2.1% of one core.

## Attacks

### Pass 1, on v1

Breaker design pass (opus, 2026-12-22, main 400aa292e), **new Highs: 3**; scripts in
`/mnt/project-files/daemon-cpu-round-246/brk/`. "A:" is the answer.

1. **High · capacity** - short fuses are mostly missed: 24 elements of 1,500 writes read 0.21 of 0.62 s, 10 of 24
   elements read 0; 60 fuses of 0.05 s in turn, 0.54 of 3.00 s. A: `unread_us` from casd's cutime, no per-element 0.
2. **High · ordering** - a second handle on the `--cpu-samples` file destroys rows: 86 of 200 daemon rows left. One
   shared handle under one `_write` held 200,000 of 200,000. A: the shared `_write` under a lock, entered after its
   owner so it leaves first.
3. **High · identity** - a fuse whose element has no traced process (a static `sh`) had no entry to land on: 1.00 s
   dropped. A: `sandbox_daemons.per_element` is its own map.
4. **Medium · signal** - bst SIGKILLed, casd and its fuses reparent and the walk loses them: 0.76 of 2.88 s. A: known
   daemons are re-read by (pid, start), and casd's children are listed from casd.
5. **Medium · capacity** - 0.2 s of EMFILE wrote two rows for one fuse, 1.58 s for 1.0 s. A: gone is ENOENT, ESRCH or a
   changed start; the reader takes the maximum.
6. **Medium · scale** - a full walk costs 33 ms at 1,000 descendants and 130 ms at 4,000; a casd with 3,000 threads,
   41 ms. A: a walk over 10 ms runs at ten times its cost.
7. **Medium · scale** - two busy Python threads in bga stretch the mean gap to 0.33 s. A: the measured mean and longest
   gaps are published, not the constant.
8. **Medium · unrun-mode** - a renamed fuse (`.buildbox-fuse-wrapped`) reads as a measured 0. A: "no buildbox-fuse was
   seen", and its CPU shows in `unread_us`.
9. **Medium · identity** - an empty view joined an empty view, 0.48 s to the wrong element. A: "" joins nothing.
10. **Medium · signal** - an interrupt in `__exit__`'s join skips the final write; today's `ElementCpuSampler` has the
    same shape. A: the thread itself takes the final read and writes the last rows; `__exit__` only joins it.
11. **Low · identity** - a skip by bare pid prunes whatever reuses it. A: skipped by (pid, start).
12. **Low · identity** - (pid, start) repeats if the pid space wraps in one tick (188 of 200 forced). A: said in Proof.
13. **Low · identity** - the prune was an exact comm, so `buildbox-run-bubblewrap` was walked. A: by prefix.
14. **Medium · failed-write · pre-existing** - a torn last invocation row raises `JSONDecodeError` in the report: UX-2632.
15. **Low · capacity · pre-existing** - `ElementCpuSampler.__enter__` lets "can't start new thread" stop the build: a
    line in the round document.

Suspects: bga as pid 1 adopting a killed show's casd; a nested action's sandbox (its view has no element: unattributed);
a `build-root` override giving every sandbox one `dir_tag`; a command under the user's own `bwrap`, pruned whole.

Held: a real Ctrl-C (daemons gone in 0.34 s, still in the tree); a nested Execute's buildbox-run tree pruned; a fork before
its exec is one key; 127,914 of 127,914 child listings under churn; views distinct over 24 sandboxes; old readers ignore the
new rows; `/dev/full`; hidepid=2.

### Pass 2, on v2

**new Highs: 1** (opus, same day; `brk/p2/`, with v3's output beside it). Pass 1's reproducers held on v2.

1. **High · capacity** - a casd that lives between two finds is never seen: six `bst build` in turn, 2 of 6 casds found and
   `available: true`; bst killed 0.4 s in read "no buildbox-casd was seen" for a 2.0 s fuse. A: find on every read while
   the walk is under 10 ms; `longest_find_gap_us` and `sandboxes` are published. Re-run on v3: 6 of 6, and 1.95 s.
2. **Medium · identity** - `unread_us` also subtracted children no figure holds, so a renamed fuse of 1.5 s read none +
   0.05 s. A: subtract only a fuse's own published CPU. v3: none + 1.49 s.
3. **Medium · scale** - charging the walk to the sleep starved the reads: 3 reads at 3,000 descendants. A: it stretches
   the finds only. v3: 21 reads, mean gap 0.10 s.
4. **Medium · signal** - the lock undid the bounded join: a `/proc` read stuck for 5 s blocked `close()` for 3.9 s. A: no
   state lock; the thread owns the state and `__exit__` only joins. By design, not run: the Guard has the cell.
5. **Low · ordering** - a fuse that leaves between its read and casd's was in both figures: 0.89 + 0.99 of 1.0 s. A: look at
   the fuses again after casd. v3: 0.99 + 0.
6. **Low · unrun-mode** - 0 was still printed for an element under one tick. A: null, and no row.

Suspects: an exception inside a tick ends the thread silently (A: caught and counted in `read_faults`); CPU in the last gap
grows with the cores its fuses hold (said in Proof). Not tried: the shared `_write` with the real `ElementCpuSampler`,
bga as pid 1, one bst restarting its casd.

## Required Fix

Measure `buildbox-fuse` (and `buildbox-casd`) CPU per capture, and state it beside per-element CPU as sandbox-layer
CPU outside every element, with its size; attribute it to an element only where the daemon is per-sandbox and its
pid is known.

## Out of Scope

Rewriting the example's generator; why the per-write cost grew with builders on CodSpeed and not here (1 vs 4
builders: `sh` 4.62 -> 5.11 s, fuse 5.20 -> 4.95 s for 4 elements).

## Acceptance Test

A capture whose element makes a write storm through the FUSE view reports the daemon's CPU, or says it was not
measured.

## Outcome

**Gap measured** - this container, 4 cores, BuildStream 2.8.1; a toy project of four 60,000-line write storms and two
spins, `bga capture run --raw-log --wrapped-log --run-dir ... -- bst --builders 2 build all.bst`. The traced half is
all the report held at `7fcf16725`:

```text
Real CPU time (getrusage): 12.43s across 18 of 18 traced processes
  storm-1.bst   1.40s CPU over 2.94s wall = 0.48 cores busy       spin-1.bst   4.68s CPU = 1.00 cores busy
```

**Close measured** - the same project, captured again after the review's fixes:

```text
Sandbox daemons: 5.92s CPU outside every element, up to 0.07s more not read
cpu_us 5920000  casd 100000  fuse 5820000  unattributed 0  unread_us 70000  fuse_views 6  sandboxes 6
daemon_reads 140  mean_gap_us 99744  longest_gap_us 100294  read_faults 0
per_element: storm-1 1450000, storm-2 1480000, storm-3 1450000, storm-4 1440000 (spins: under a tick, no row)
page: "The build cost 16.5 s of CPU, read from 18 processes; none went unmeasured. BuildStream's sandbox daemons
       (buildbox-fuse serves each sandbox's files, buildbox-casd the cache) spent 5.9 s more, in no element's
       figure, and up to 70 ms more was not read."
card: storm-1.bst  CPU burned 1.5 s  buildbox-fuse CPU 1.4 s ("Not part of CPU burned. Grows with ...")
```

**Mutation table** - each applied alone to the final code; the count is the run's own, of 45 tests with `bst` on PATH;
the last three rows are the later passes', of 51 without it.

| mutation | red |
|---|---|
| prune dropped; by exact comm; under casd; show's skip dropped | 1 each |
| re-find instead of re-read; find every 1 s | 12; 2 |
| any OSError is gone; sum rows; rows keyed by pid; start ignored on re-read | 2; 1; 1; 1 |
| unread dropped; every child subtracted; second look; one settle pass | 2; 2; 2; 1 |
| a failed re-read keeps the bound; only a fuse's does; a raised tick does | 3; 1; 1 |
| no bound before the first settle; a gone casd loses it | 1; 3 |
| casd ownership overwritten; own CPU not monotone; a reaped show skipped | 1 each |
| non-fuse rows not re-read; a faulted read counts; a faulted find counts | 1; 2; 1 |
| open read gap, open find gap not counted; mean gap is the longest | 1 each |
| a refused row dropped; closing row beside it; `_write` says it landed | 1 each |
| re-read cost unbounded; the walk charged to the reads | 1 each |
| any "daemon" line is a row; no type check; partial unread sum; no faults reason | 1; 1; 3; 2 |
| join by order; on `""`; `dir_tag` before `resolved` | 2; 2; 1 |
| 0 for no casd; no fuse; no daemon; no unjoined reason | 1; 2; 1; 1 |
| teardown read; write lock; join unbounded | 3; 1; 1 |
| a tick's exception uncaught; a refused thread raises | 2; 2 |
| not in the `with` line; no attach; no terminal line; shim names no view | 2; 2; 1; 2 |
| join row dropped; a block for an old samples file | 2; 2 |
| disclosure's C keys, reason, per_element lines dropped | 1 each |
| `analyze` drops the block; keeps `per_element`; drops it or publishes totals with nothing measured | 1 each |
| page: no sentence; pairs dropped; no static lead; no reason; no card row, help, labels | 1 each |
| bound set only by a settled pass; faults said only with no bound; every refused row asked again | 1 each |
| a casd under a casd skipped; settled once gone; not taken from its parent's unread; nor its reaped | 2; 2; 2; 1 |
| the write or the walk charged to the re-read; re-read cost, walk spacing unbounded; page silent on faults | 1 each |

Built past the Decision's `Files:`: `bga/report/json.py` (`analyze` dropped the block), `bga/viewer/format.js` (the
daemons' labels), the docs that count keys or map modules, ci.yml's bst-tier pin (one more) and the rail-split pin
(57/5 to 58/4: the longer CPU sentence). A fuse joins an element only where the invocation record is kept
(`--wrapped-log`, `--run-dir`, `--invocation-log`); bare `capture run` publishes it all as unattributed and says why.
Past it too: a re-read's own CPU, times ten, spaces the reads (a walk has its own spacing and a blocked write none).

**Reviewed** - three breaker passes on the code, 0 Highs: the first found 4 Mediums (a stale bound after failed reads, a
lost row, a block `analyze` dropped, an old samples file, now UX-2633), the second 2 in the answers (a total that looked
whole after a missed casd; a 1 s stalled write that blinded the sampler for 10 s, 9 of 60 fuses read, now 56), the third 1 in those (a casd behind a wrapper of its name, unread). No
pass has read that last answer; its guard runs the shape on real processes.
