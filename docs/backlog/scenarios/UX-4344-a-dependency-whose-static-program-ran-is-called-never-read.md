# UX-4344: a dependency whose static program ran is called never read

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** walk seed 14, finding 9 (2026-12-30) | **Serves:** R2, R1 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_dependency_an_unseen_program_may_have_read_is_no_candidate.py`

**Raises:** `tools/bst_native_build_tracer.py`: one more reason to doubt the opens, beside the two that are there.

## Motivation

An element runs a static program that `tools.bst` stages. Captured without the spine, `bga correlate` says of that very dependency:

```text
cstatic.bst, gostatic.bst (2 elements, 100% of the critical path each):
  - opened no file staged by 1 declared build dependencies each (2 edges across the 2) — worth checking whether those edges are needed at build time
```

The hook does not see a static program, so nobody saw what it opened. The report already knows that much is missing: `missed_cpu_us` (`UX-4320`) is 3.44 of 3.44 s for the C program and 9.56 of 9.57 s for the Go one. A reader who drops the edge breaks the build.

## Decomposition

surfaces: `bga/correlate.py`, `bga/findings.py`
inputs: an element whose static program is all of its work, or a small part; one whose CPU was seen whole; no missed-CPU figure; the spine on
journey: a developer who follows the advice on a declared dependency
track: judgement

## Decision

```text
Route:     the kernel's count of an element's CPU against its records' (`missed_cpu_us`) says that a program ran unseen. From 0.25 s on, from 5% where that is over 50 ms, from
           half of it, or where the count is not known, an unread dependency goes to `skipped` with the figure and the flag that would settle it
Rejected:  any missed CPU: a shell's forks leave some, so all 37 candidates of three real captures would go
           a mark on the candidate: `bga correlate` and the comment would each have to read it, and one that did not would still give the advice
```

## Required Fix

Where the capture missed a process of the element, a dependency that nobody was seen to open is not listed as never read, as `UX-3292` has it for a process that ended without a word.

## Out of Scope

A capture with the spine, which sees the program.

## Acceptance Test

The two elements above list no such dependency; an element all of whose CPU was seen still does. Mutation: the missed CPU is not asked.

## Outcome (round 367, 2026-12-30)

**The limits**, over the three captures of round 360 that recorded opens (freedesktop-sdk): their 37 candidate pairs are of elements that miss at most 3.9% and 0.123 s of their CPU, all of it a shell's forks. The limits withhold none of them. 50 ms is for a build of half a second, where forks alone are 8% (25 to 47 ms in `cmake` and `make`; `examples/07`'s candidate is one).

**The gap and the close**, a real build under BuildStream 2.8.2, `--trace-opens --trace-spine=off`. `cstatic.bst` runs a static program of `tools.bst`; `seen.bst` runs a dynamic one and declares `data.bst`, which it does not read:

```text
before   cstatic.bst  never read: data.bst, tools.bst          seen.bst  never read: data.bst
after    cstatic.bst  skipped: 2,001 of the 2,008 ms of CPU of cstatic.bst went to processes that left no record, as a static program or a shell's own fork does,
                      and may have read tools.bst; a capture with `--trace-spine=on` sees them
         seen.bst     never read: data.bst
```

`bga correlate` no longer names `cstatic.bst`. With `--trace-spine=on` it reads as before.

**Mutations**, each alone, over the guard's 17 cells:

```text
the missed CPU is not asked       8 failed      0.25 s out         1 failed      any row of coverage vouches      1 failed
the report does not pass it on    1 failed      50 ms out          1 failed      the spine vouches for nothing    1 failed
half of its CPU out               1 failed      5% out             2 failed
```

**Deviation:** a static program of 20 ms beside 2 s of seen work is under the limits, and its dependency is still a candidate. `bga correlate` says so beside each, and `UX-4580` is filed for it.
