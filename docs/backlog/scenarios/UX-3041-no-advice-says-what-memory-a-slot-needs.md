# UX-3041: no advice says what memory a slot needs, or how many links fit at once

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-2667 | **Found by:** the owner (round 273) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`UX-2667` takes a slot at 4 GiB at most, for every project. The user can move that with `--jobserver-slot-memory`, and nothing
says to what. The owner asked for the second layer on 2026-12-23: tuned on historical data. A capture holds it already, each
command with its peak, and only a script outside the tree reads them (`memory-gate-round-273/observe/`):

```text
$ python3 observe.py --trace graph300-b2-partial.trace.log.gz      (project drive, memory-limit-round-249/)
tools: 3916 jobs of listed tools; 0 above 512 MiB
  cc1plus              134 jobs, median   0.25, 99%   0.25, largest   0.25 GiB
  ld                   454 jobs, median   0.01, 99%   0.02, largest   0.03 GiB
```

## Decomposition

surfaces: `tools/bst_native_build_tracer.py` (the capture's report), `bga/findings.py` (the advice line)
guards: a trace of small compiles and a few large links gives a size that holds the compiles and a link limit that holds the links
gap: the peaks are in the trace, and the only reader of them is a script outside the tree
track: judgement

## Required Fix

From one or more recorded builds: a size for `--jobserver-slot-memory`, and how many of the large jobs fit at once beside the
rest on the host at hand, with the peaks that gave them. Overlaps count, not only sizes. The user sets both; nothing is applied.
An incremental build ran few jobs, so the advice says which builds it read and refuses one with too few.

## Out of Scope

Applying it (`UX-3042`). A list of the next build's jobs: it is right only for a cold rebuild of the same commit (`UX-2667`).

## Acceptance Test

On the scripted host the advised size and limit bring `UX-2667`'s attacks 5 and 6 through, and a trace with no large job
advises nothing (container).
