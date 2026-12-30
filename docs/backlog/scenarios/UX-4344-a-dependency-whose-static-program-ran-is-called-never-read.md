# UX-4344: a dependency whose static program ran is called never read

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** walk seed 14, finding 9 (2026-12-30) | **Serves:** R2, R1 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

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

## Required Fix

Where the capture missed a process of the element, a dependency that nobody was seen to open is not listed as never read, as `UX-3292` has it for a process that ended without a word.

## Out of Scope

A capture with the spine, which sees the program.

## Acceptance Test

The two elements above list no such dependency; an element all of whose CPU was seen still does. Mutation: the missed CPU is not asked.
