# UX-1432: the Plane 2 report parses the whole raw log on one core, and only after the build

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** Ruslan, "bga snapshot still takes about 10+ minutes on my project of 3x free desktop-sdk size" (2026-11-29); [the tail audit](../../audits/perf-snapshot-tail-2026-11-29.md) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** test_the_records_parse_in_pid_shards.py

## Motivation

The audit's fixture (3,335 elements, the real fdsdk hook log rescaled,
spine on) reads `load_and_summarize` at 91 s / 807 MB for 1M processes
and 190 s / 1,490 MB for 2M: linear in processes, on one core, after the
build, while the host's other cores idle. The fdsdk libxml2 slice alone
traced 1,082,560 processes, so a project three times fdsdk's size is
near 10M: about 16 minutes and 7 GB by the same line. After `UX-1430`
and `UX-1431` it is 75-80% of the tail. cProfile shares at 1M:
`stream_trace_events` + `_parse_event_head_fast` 26%, the fold's `add`s
34%, `merged`/`_merge_plan` 15%, `parse_open_lines` 6%.

## Decomposition

Input classes: a hook-only log, hook plus spine, opens on and off, gzipped and plain, an interrupted build's truncated last line. Journey: `bga snapshot`'s `Plane 2 report` row.

## Required Fix

Take the parse off the tail's single core. Two shapes, to be decided:

- **During the build.** A reader tails the raw log as the hook writes it
  and builds the packed records (`PackedRecords`, `UX-1242`) as it goes,
  so only the fold and the opens pass remain after the build. It costs
  one core during the build, which the capture must then say it took.
- **Across cores after it.** Byte ranges cut at record boundaries, each
  parsed to packed records in a worker process; pairing keys carry an
  invocation, so a range's unmatched ends are joined at the seams.

Either keeps the report byte-identical (sorted-key sha256) on the
audit's logs.

## Out of Scope

Rewriting the parse in C.

## Acceptance Test

On the audit's 2M-process log, the tail's `Plane 2 report` row reads
under half of 190 s on a four-core host. The report is identical, by
sorted-key JSON, between the serial (`workers=1`) path and every shard
count 1-8, with and without an invocation log, and from one run to the
next, after the one re-baseline `UX-1439` records (Ruslan, 2026-11-30).

## Outcome (round 177, 2026-11-29) — 🟢 Done in round 178: 72.6 / 75.4 s against the 95 s bar

**Decision.** Across cores after the build, Ruslan's choice on the
card (2026-11-29). The build is measured untouched. The shard is the pid: every
event of one `_pair_key` carries it, so pairing within a shard is pairing
over the log, with no seam to join. Each shard reads the whole log and
parses only its own pids. A record's place in the log breaks ties on
`start_ts`, so the shards merge to the one-pass order. The opens pass
runs as one more worker, and its reader's `finish` takes `resolved` in
the parent. Workers are plain `python -P` interpreters, because spawn
re-runs the caller's script and fork copies `UX-1430`'s thread. A failed
worker's share is parsed in process. The pool is used from 64 MB of log
up, `min(usable CPUs, 8)` shards: affinity and the cgroup quota.

**Gap measured.** `de60350c` + `UX-1430`/`UX-1431`, the audit's fixture,
four cores: report 26.0 s at 248,545 processes, 88.3-92.2 s at 1M,
190.2 s at 2M.

**Close measured.** 15.5 s, 59.6 s (110 s of CPU) and 122.1 s. The
sorted-key sha256 is unchanged on all three: `e541fac6468c9a6e`,
`0e1cf8b8055fc3cc`, `0f1963acf2f0ec8b`. Parent VmHWM 852 MB at 1M
against 803 MB. The fold (`Plane2Fold.add` over `merged()`) is now the
floor, 64% of the parent's profile at 248,545 processes.

| mutation | reddened |
|---|---|
| shard by line length, not pid | records, 1 failed |
| `extend` without the shape map | the store clause, 1 failed |
| `extend` without the object offset | 1 failed |
| no tie-break on place | records, 1 failed |
| an open record without `_OPEN_AT` | 1 failed |
| counts from the first shard only | 1 failed |
| every event at place 0 | 1 failed |
| the worker imports `tools.` by name | the wheel-layout clause, 1 failed |
| `os.cpu_count()` for the pool | the CPU clauses, 2 failed |
| `load_and_summarize` keeps the store | the lifetime clause, 2 failed |
| a refused launch raises | the launch clause, 1 failed |
| the quota at the mount root only | the parent-slice clause, 1 failed |
| every refused launch parsed per shard | the launch clause, 1 failed |

**Deviation.** The opens pass moved too: it is independent until
`finish`. The during-the-build reader stays unfiled until the fold is
the question.

**Open.** The Acceptance Test asks under 95 s at 2M; 122.1 s is 27 s
above it, so the row stays open. What is left is the fold, on the
parent's one core.

**Review (#355, 2026-11-29).** Fixed with a guard each: a worker starts
by the module's own name, so an installed wheel's
`bga._tools.bst_native_build_tracer` no longer falls back to a serial
re-parse per shard; the pool reads usable CPUs, so `taskset -c 0` is
serial; the fold's frame owns the packed store, so it is freed before
the opens result is unpickled.

**Second review (#355).** A `Popen` refused at a process limit returns
no worker, so that share is parsed in process; the quota is the tightest
`cpu.max` (or v1 `cfs_quota_us`) on this process's cgroup path, leaf to
the visible root, as `tools/jobserver/memory.py` reads memory.

**Third review (#355).** When no record worker starts, the log is read
once in process, not once per shard.

**Close (round 178, 2026-11-30).** The combined reading of `670810d6` (UX-1436..1440 merged), 2M, four cores, against `46463db6`: report 72.6 / 75.4 s with the invocation log, under the 95 s bar. Identity: the sorted-key sha256 is `457aa26224673c64` at 248,545 and `3d130fe8824af3a0` at 2M, serial equal to sharded, held by UX-1439's guard.
