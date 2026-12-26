# UX-3782: the report's memory at 2M processes nearly tripled since round 178, and nothing watches it

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-1437`'s closing reading, round 326 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_report_fits_a_budget_per_process.py`

## Motivation

At 2M processes the `Plane 2 report` row's peak is 648 MB on `2a97919a1` (round 178's merge) and 1,846 MB on main, two runs each on one host. That is above where that round began
(`46463db6`: 1,510 / 1,577 MB). At 248,545 processes, `step.py`, one run each:

```text
tree                       parent VmHWM   largest worker   worker CPU
2a97919a1  2026-11-30        191 MB          108 MB          21.5 s
9d12bd20f  2026-12-06        253 MB          160 MB          25.2 s
5e09bdf53  2026-12-20        274 MB          161 MB          26.9 s
b1491182e  2026-12-24        287 MB          185 MB          37.2 s
e9256cf33  2026-12-26        353 MB          188 MB          37.1 s
```

No one commit did it: each section added state and time per record, and no guard reads either. By the 2M line a project near 10M processes needs about 9 GB for the
report on the build host. That is an estimate, not a reading.

## Decomposition

surfaces: `tools/bst_native_build_tracer.py` the shard records, their pickles and the fold's state; `tools/native_trace/` folds
inputs: the audit's log at 248,545 and at 2M; with and without `--jobserver`
track: judgement: which state may be packed or dropped, and where the budget is read

## Required Fix

Name what the added memory holds, give back what no section reads, and put a budget per process on the report's peak and CPU that a change has to meet or move on purpose.

## Out of Scope

`UX-3780`'s per-line calls and `UX-3781`'s second pass.

## Acceptance Test

The parent's peak at 2M processes is at most 1,000 MB with the report unchanged, and a guard on a generated log reddens when a fold keeps one more string per record.

## Read before the design (2026-12-26, one 4-core container, main `e9fc7c600`)

The fixture above is the hook's format of November: its spine ENDs carry no `maxrss_kb` and its STARTs no `jsauth=`. Three logs in today's format, made from a freedesktop-sdk
capture's head by the same generator; `one-off` gives 30% of the processes a command of their own, where the capture has 29% (846 of 2,894) and the first log 3%.
Peak RSS sampled every 50 ms:

```text
log, processes                   parent    opens worker   fold workers     all at once
November, 2.0M                  1,844 MB     1,047 MB      435-574 MB       2,616 MB
today, 2.0M                     1,845 MB     1,903 MB      509-655 MB       3,859 MB
today, one-off, 237k              455 MB       342 MB      120-136 MB         834 MB
```

What holds it, live, 237k processes: the opens reader's dicts by pid 149 MB (`images` 75, each pid's program 19, `dropped_by_pid` 17), loaded beside a fold no
section reads any more; the fold's `lineage`, owner copies, slot-memory uses and recc processes, which only questions inside one sandbox read; four partials
held until the last arrives; and each signature one element alone ran, which no finding can use.

## Decision

```text
Route:     answer in the shard what one sandbox decides, hand the parent only what crosses elements, and let nothing outlive its reader
Shard:     `partial` finishes the -j1 ancestry (`held`: per -j1 invocation, two flat arrays of the descendants' spans that
           show where it is the innermost in its own shard, so nested makes keep a process about once), the slot-memory bounds and the recc classes,
           and drops the processes they were read from; the concurrency columns leave it sorted
Aside:     a worker writes the signatures one element ran, and the owner texts, to a file beside its pickle in the pool's scratch; the partial
           keeps eight-byte digests. The parent reads back an entry whose digest two shards, a kept entry or an unresolved bucket has, and the
           texts the report names. Findings still compare whole signatures, so a digest collision there costs a read, never a row
Parent:    absorbs each partial as it arrives; the fold is gone before the opens reader loads
Opens:     pids as numbers; each pid's program four bytes in pages of 32; a row per window only for a counter above zero, largest per
           (pid, image) and summed per pid as today; `*_by_pid` a read-only mapping over the same columns
Tie:       two -j1 makes of one element with one start and one end are one make holding both's descendants; today the row,
           which is the shard's order, picks one
Unnamed:   an unresolved bucket keeps every signature's text, as today (359 bytes a process at 48,000 processes in one bucket, main 722): the capture has no element to fold by
Budget:    bytes a process, as a slope between two generated logs, so no constant hides in it: the parent's peak, a fold worker's, the opens
           reader's; and calls a process (`sys.setprofile`), which no machine moves
Rejected:  a smaller pickle: the parent holds what it loads, not what it reads
           the workers kept alive for a second question: four stores held while the parent merges
           numpy columns: a dependency for one reader
Files:     tools/bst_native_build_tracer.py
           tools/native_trace/slot_memory.py
           tools/native_trace/recc_cost.py
           tests/unit/test_the_report_fits_a_budget_per_process.py (new)
Size:      about 420 lines
Guard:     the new file: the four slopes on a log of one-off commands, several sandboxes an element and a -j1 make; any shard count gives the
           serial report byte for byte with the texts set aside
Mutation:  keep one more string per record; hold the partials in a list; keep the fold past its report; read back no entry two shards share
Class:     product
Invariant: a process is counted once whatever the shard count; the report is the one-shard report byte for byte
Proof:     may I drop these processes: every reader of them asks inside one sandbox, and a sandbox's lines all route to one shard (`_route`)
           is an entry needed: its digest, in the shards' sorted lists, all loaded before the first is read back
           is the file mine: written and closed before the worker's pickle, whose arrival is the worker's exit 0; removed by the pool's `close`
Split:     one track with `UX-3781` and `UX-3293`: one file, one merge
Question:  none
```

## Attacks

A breaker's pass over the design and its prototype, 2026-12-26: one new High. "Changed" is the design's answer above.

- two `-j1` makes of one element in two shards with equal times: the same figure for any shard count - failed, on main too; changed (`Tie:`)
- eight nested `make -j1` over one element: the parent's slope stays the budget's - failed at 964 bytes against 68 under `-j4`; changed (`Shard:`)
- a log whose elements never resolve: written as the exception (`Unnamed:`)
- `img=` and counters past 64 bits: main's totals, or a stated cap - capped at the largest 64-bit number, as is a pid
- one signature in one element per shard, in a kept entry, in an unresolved bucket: the serial findings - held
- `_digest` cut to 7 values: the findings do not change - held, 16 runs
- a worker killed at its phase-A pickle, its aside file or its result, or `/dev/full` under any of them: the serial report, no scratch left - held
- a shared shim pid with recc, no `inv=`, raw bytes, torn and spliced lines: 1 to 8 shards as serial - held
- an aside file that vanishes after its worker's exit 0: raises, as a vanished pickle does - not reproduced, accepted

## Outcome (round 331, 2026-12-26) — 🟢 Done

**The gap and the close, measured** at 2M processes, peak RSS every 50 ms, one run a cell, `docs/audits/data/round-331/`:

```text
$ python3 report_memory.py <tree> <log>
log                          tree         parent      opens worker   all at once   report
November (p2m)               e9fc7c600    1,844 MB      1,047 MB       2,616 MB    9335bbe55a501fa7
                             this           340 MB        211 MB       1,955 MB    9335bbe55a501fa7
today, one-off (u2m)         e9fc7c600    2,667 MB      2,270 MB       4,375 MB    24f18ef1d7c153cc
                             this           732 MB        704 MB       2,693 MB    24f18ef1d7c153cc
```

The filed bound, 1,000 MB with the report unchanged, holds on both. What is left at once is the four fold workers, 430 to 710 MB each.
Wall time is not a reading of the last two rows: a breaker ran beside them. The prototype on a quiet host took 160.5 s against 224.9 s on `u2m`.

**The budget** a later change has to meet, bytes and calls a process as slopes between two generated logs (`budget_slopes.py`), Python 3.11 to 3.14:

```text
                               base    this         budget
parent, bytes                1,017     210 to 244      255
opens reader, bytes            440      31              35
fold worker, bytes           1,100     1,100         1,130
fold worker's store, bytes     247     247             275
fold, calls                    696     723 to 731      745
opens reader, calls            143.6   125.7           128
```

A change moves a budget by editing the number, with its reason in that change's task file.

### Mutations verified red and reverted (12)

Each reddens the file that `Guard:` names.

- one more string kept per record, in the store and where partials meet
- the partials held in a list
- the fold kept past its report
- every signature kept
- the texts kept in memory
- an entry two shards share not read back
- nested makes not clipped
- two equal makes told apart by row
- the partials held by `FoldShards.fold`, or listed by its caller
- one more expression per START

### Deviations

- Two `make -j1` of one element that share their start and their end are one make in `serial_wall_under_jobs_one_s`; the row that a shard gave them picked one before.
- The fold makes more calls than base (728 against 696), for the smaller partial; the wall is lower because the parent merges less.
- An unresolved bucket keeps each signature's text, 359 bytes a process.
