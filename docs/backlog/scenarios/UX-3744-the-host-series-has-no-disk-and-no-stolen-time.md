# UX-3744: the host samples hold no disk activity and no stolen CPU time

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the state overview of 2026-11-22 and `UX-2283`'s design; the triage of proposals never filed, 2026-12-26 (Ruslan's choice; round 324) | **Serves:** R5, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_the_host_series_names_what_slowed_it.py

## Motivation

Sizing an agent means CPU, memory, disk and network. The host samples hold CPU, memory and load. `read_cpu_sample` reads the kernel's CPU line, where stolen time is a
column, and publishes only the busy sum and the total; nothing reads `/proc/diskstats`. A build that waits for its disk, or whose virtual machine lost CPU to a
neighbour, looks like a slow build with no cause.

## Decomposition

surfaces: `tools/bst_native_build_tracer.py` `read_cpu_sample` and `read_host_sample`, the utilisation reader, the page
inputs: bare metal with no stolen time; a virtual machine; a container that sees the host's disks; an older capture
track: judgement: which devices count, and per host or per cgroup

## Required Fix

Each sample carries the disk's read and written bytes and its busy time, and the stolen time; the report states both where they are large enough to matter.

## Out of Scope

Network traffic, which the cache figures cover in part. Blaming one element for a disk's load: the host's counters cannot say it.

## Acceptance Test

A planted writer shows in the series within 10% of its bytes; a constructed CPU line with stolen time gives that share; an older capture reads as not measured.

## Decision

```text
Route:     per host, not per cgroup: the same scope as every other sample. `/proc/diskstats` for whole disks only, and two more columns of the CPU line
Disks:     a name in `/sys/block` that backs onto no other disk (`slaves/` empty) and is not `loop`, `ram`, `zram` or `zd`: partitions, dm, md and loop
           would count one write twice. Each disk's counters are differenced on their own, so a disk that appears mid-build adds only what it then does
Sample:    `disk_read_bytes`, `disk_write_bytes` since the capture began; `disk_busy_share` of the busiest disk over the gap, stamped at its own read;
           `cpu_stolen_cores` and `cpu_iowait_cores` over the gap. A key that could not be read is absent, never 0. One more sample is taken as the build ends;
           under half an interval after the one before, it carries the bytes and no rate
Waiting:   a busy disk is not a build that waits (a fast disk is busy at a tenth of its load). The kernel's iowait column is: a core idle while a read or
           write it began is not done. It is on the line already read, and needs no pressure file, which RHEL turns off. It is the least the disk
           cost: a core with other work is not idle, so the report says "or more". Counted only in a gap where a disk was busy for a tenth of it
Busy:      `cpu_busy_cores` keeps the stolen time inside, as today: the pool and the advisor read it as demand. The report says how much of it was stolen
Report:    `utilization_envelope` gains `stolen_share` and `disk_wait_share`, each over the core time that the host's work asked for (busy, stolen
           inside, plus iowait), the disk's bytes, its busy share at p95 and the bytes swapped (at a tenth of the traffic the advice is to stop that first); null where not measured. At 5% and more, and 0.05 of a core on average, the finding `cpu-stolen` or `disk-wait`,
           and the envelope's headline names it. Five counter tracks in the timeline
Rejected:  `/proc/pressure/io`: off on RHEL by default, and it agrees with iowait here (direct 600 MB write: 385 ms full, iowait 420 ms, wall 528 ms)
           the sum of the disks' busy times: above 1 on two disks
           per cgroup `io.stat`: bst's sandboxes and its cache daemon are not in one cgroup of ours
Files:     tools/bst_native_build_tracer.py
           bga/utilisation/envelope.py
           bga/host_loss.py (new)
           bga/findings.py
           bga/schemas.py
           bga/disclosure.py
           tools/bga_timeline.py
           docs/spec/trace-dictionary.md
           tests/unit/test_the_host_series_names_what_slowed_it.py (new)
Size:      about 200 lines
Guard:     the new file: a planted writer within 10% of its bytes, a constructed CPU line, constructed disk tables (partition, dm, loop, a disk that
           appears, a counter that falls), an older series as not measured
Mutation:  count partitions; keep `slaves/` disks; stolen out of the CPU line; a missing column read as 0; the threshold dropped
Class:     product
Invariant: a sample's figure is a difference of one counter of one device or CPU line, over the gap between its own two reads
Proof:     whose bytes: the kernel's per-disk row, joined on its name; a name not in both reads gives no difference
           whose cores: idle, iowait and steal of one line read once, over that line's own total
           a counter that falls gives 0, and a file that cannot be read gives no key and no failure of the build
Split:     none
Question:  none
```

## Attacks

A breaker's pass over the design, 2026-12-26, before any code. "Changed" is the design's answer above.

- two fdatasync writers beside 4 spinners on 4 cores: iowait 0.7%, disk 83% busy, against 70.5% on an idle host - broke "agrees with iowait"; changed (`Waiting:`, a lower bound and said so)
- a writer that ends in the last gap: 0 bytes in the series, 105 MB in the kernel - broke; changed (the last sample)
- an io_uring read on an empty pipe: 196 jiffies of iowait, disk 1% busy - broke; changed (a gap counts only with an active disk)
- a planted writer with no fsync: 0 bytes, rightly; the guard syncs, and the field says "reached the disks"
- a CPU line of 4 or 7 columns: an `IndexError` would take the pool's busy figure too - only the missing key is left out
- 0.02 cores busy and 0.002 waiting: 9% of nothing - broke; changed (0.05 of a core)
- `/sys/block` missing, or loop and zram alone: a sum of nothing is 0 - no key
- a disk that leaves, or returns with lower counters - each gap's difference is added up, never current less first
- a pause between the read and its stamp - stamped beside the read, and capped at 1
- NVMe multipath, one write on the disk and on its path - suspected; the path counts and the disk does not
- a hypervisor that does not report stolen time - reads 0, and the guide says so
- the pool's 250 ms tick - held: keys are read by name, and the disks are read by the host's sampler alone

## Outcome (round 336, 2026-12-26) — 🟢 Done

**The gap**: a build that waits for its disk, or lost CPU to a neighbour, had no figure for either. Stolen time was inside "cores busy", so it read as the build's own work.

**The close**, a real series beside a fixture's run, while 1,000 MB went to the disk with `dd oflag=direct`, this container:

```text
planted 1,048,576,000 bytes, the kernel's counter 1,048,748,032, the series 1,048,748,032
$ bga analyze run
  11.1% or more of the core time asked for was idle, waiting for a disk
    -> Put BuildStream's cache directory on a faster disk, then build again.
    0.23 of 4 cores on average; the busiest disk was busy 40.6% of the time at p95; the host's disks read 4.0 KiB and wrote 1000.2 MiB
```

A constructed CPU line with 40 of 200 jiffies stolen gives 0.4 of 2 cores. An older series gives null in all eight new fields and no finding.

Run again on `42e254a79` for this record, one mutation of them all:

```text
$ python -m pytest -v -n0 tests/unit/test_the_host_series_names_what_slowed_it.py -k "planted_writer or cpu_line or older_series"
...::test_a_cpu_line_gives_the_cores_lost PASSED
...::test_a_shorter_cpu_line_loses_only_its_own_keys PASSED
...::test_a_planted_writer_is_in_the_series_though_it_ends_in_the_last_gap PASSED
...::test_an_older_series_reads_as_not_measured PASSED
4 passed, 19 deselected in 0.98s
```

One mutation, the wrong CPU column: `"cpu_stolen_jiffies": 7` -> `6` in `tools/bst_native_build_tracer.py`.

```text
$ python -m pytest -q -n0 tests/unit/test_the_host_series_names_what_slowed_it.py
E   assert (0.0, 0.2, 1.4) == (0.4, 0.2, 1.4)
FAILED ...::test_a_cpu_line_gives_the_cores_lost
1 failed, 22 passed in 1.28s                                         (reverted: 23 passed in 1.28s)
```

### Mutations verified red and reverted (21)

Each reddens the file that `Guard:` names: partitions, stacked disks, loop devices and a multipath disk counted twice; the wrong CPU column; a short CPU line; no last sample; a rate over the last sliver; a new
disk's total since boot; a counter that falls, of a disk and of iowait; a share over 1; the two floors; a wait with no active disk; a series that was not measured; the findings left out of the report;
the timeline without the tracks; swapped-in pages not counted; any swapping named first; swap that no disk held.

### Not shown

No host here reports stolen time to speak of (0.006 of a core), so the finding `cpu-stolen` was seen on constructed input alone. The published freedesktop-sdk captures hold no
host series: their job runs the tracer without `--host-samples`.

### After the reviews

- The breaker, on the built code: a last sample a few milliseconds after the one before changed the p95 and the verdict. `Restores:` a sample's figure is a difference over the
  gap between its own two reads, and that gap is comparable with the others.
- The verifier: a host that swapped only in, or outside the 40 windows listed, was told to buy a faster disk. The advice reads the whole series now.
