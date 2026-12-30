# UX-4540: a program that a shell's fork started is counted as build work, not as configure

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-4463` | **Found by:** `UX-4463`'s reading of a real `configure`, 2026-12-30 | **Serves:** R1, R2 | **Topic:** analysis | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_shells_own_forks_say_their_cpu.py`

## Motivation

`configure_phase` follows each process up to a `configure`. `x=$(echo a | sed s/a/b/)` in one forks twice, and the parent of `sed` is a shell's fork that has no record. The chain ends there and `sed` is build work:

```text
patch 2.7.6, ./configure && make, 5,583 processes, hook only     configure   build    share
as published                                                     8.0 s       21.2 s   27%
each fork's child under the process it was forked from           21.4 s      7.8 s    73%
```

1,392 processes had such a parent; the line that `UX-4463` adds names it for 1,391.

## Decomposition

surfaces: `stream_records`, `_ConfigurePhase` in `tools/bst_native_build_tracer.py`
inputs: a fork of a fork; a fork that was killed; a pid used again; a parent that ended before its fork
track: judgement: how the reader learns a fork's parent after the fork's child has ended

## Decision

```text
Route:     the reader notes each START whose parent has no open record. A fork's END for such a pid is kept on the record of the process it
           names, `fork_pids`, and `_ConfigurePhase` takes each as a process with that parent. A pid that has a record keeps it
Rejected:  every fork kept: 787,540 in one build, and only those with a program under them are asked for
           the hook reading its parent's parent at START: an open, a read and a close for every process
Files:     tools/bst_native_build_tracer.py tests/unit/test_a_shells_own_forks_say_their_cpu.py
Size:      about 20 lines, 40 of tests
Guard:     the new file of `UX-4463`: a real `configure`-named script, and written logs for each input
Mutation:  the links dropped; a link that replaces a record's own parent
Class:     product
Invariant: none
```

## Required Fix

A program under a fork of a `configure` script is configure work.

## Out of Scope

`blocked_unparented`: Declined: it says how many parents the capture lacks, and that stays so.

## Acceptance Test

The build above: the configure share is within 5 points of the CPU that `./configure` alone and all it waited for cost by the kernel's count. Mutation: the links dropped.

## Outcome

`docs/audits/data/round-365/missed_by_forks.py` on patch 2.7.6, `./configure` and `make` apart, the kernel's count of each from outside:

```text
                 configure's share: by the kernel   in the report
main f3c564b37                              77.6%           25.8%
this row                                    74.6%           73.7%
```

**Mutations**, 3, each red: the links dropped; a link that replaces a record's own parent; a fork that is pid 1 of a namespace inside linked to every orphan.

**Not reached**: `( cc & )`, whose shell is gone before `cc` starts, says `ppid=1` and stays build work; so does what a killed fork started.

**Deviation:** none.
