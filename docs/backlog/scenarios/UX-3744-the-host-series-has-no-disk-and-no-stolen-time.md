# UX-3744: the host samples hold no disk activity and no stolen CPU time

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the state overview of 2026-11-22 and `UX-2283`'s design; the triage of proposals never filed, 2026-12-26 (Ruslan's choice; round 324) | **Serves:** R5, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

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
