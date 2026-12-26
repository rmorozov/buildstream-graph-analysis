# UX-3293: the opens reader pays per process and per staged file

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** round 291, the breaker's second pass on UX-1802, and round 274's | **Serves:** R3 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `tracer` · slow

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

The opens pass of the Plane 2 report grew twice with nothing to hold it. Round 274: a block of one line costs the reader four times a
line of a long block (1,000,000 paths, 5.56 s against 1.42 s). Round 291 (`UX-1802`): it reads each START and END too, 5.1 s of CPU for
400,000 processes, 3.3 s before, and the aliases of 900,000 staged files hold about 350 MB while an element is judged.

## Joined in round 325

Raised from Low (`UX-3751`): rounds 274, 291 and 310 each found a reader whose cost grows with the build.

## Decomposition

surfaces: `OpensReader._image` and `_tails` in `tools/bst_native_build_tracer.py`
inputs: a log of many short processes; one of long blocks; a dependency of 900,000 files; a consumer with no unknown path
journey: capture, then the Plane 2 report

## Required Fix

Read a START's program and its end without a regular expression per line, and keep an alias set only for the names a consumer opened
under a path nobody staged.

## Out of Scope

The hook's log format.

## Acceptance Test

A synthetic log of 400,000 processes reads in no more CPU than before `UX-1802`, by a count of regular-expression calls rather than a
clock; the alias set of one dependency is bounded by the consumer's unknown paths. A mutation that builds every alias reddens it.

## Read before the design (2026-12-26, main `e9fc7c600`)

237,059 processes in today's format, 960,638 START and END lines: 7.4 s CPU, one regular expression for each. 900,000 staged files: the aliases hold 471 MB.
A split in place of the expression is slower (8.4 s), so a count of expressions alone would pass a slower reader; the guard counts every call.

## Decision

```text
Route:     read a line's sandbox by the text that names it, seen before; read a spine line not at all; ask the files about the opened paths
Line:      a whole line of one head goes straight to its reader. A spine line with no `exit=signal:` changes nothing and is passed over. A hook line whose
           `element=E inv=I` text was read before, with `ppid=` and `ts=` in place, is cut by `find`; any other takes the expression as today
           and its sandbox is then known. A capture with a shared shim pid always takes the expression
Aliases:   a dependency's files sorted by a hash of their last directory and name, eight bytes a file. An opened unknown path has the same two when it is an
           alias of one, so its run is found by bisection and asked with `endswith`; paths of one run are asked together
Rejected:  a set of only the consumer's names: rebuilt per consumer, and 500 consumers of one large dependency scan it 500 times
Files:     tools/bst_native_build_tracer.py
           tests/unit/test_the_opens_pass_reads_a_line_once.py (new)
Size:      about 110 lines
Guard:     the new file: no expression per START or END on a plain log and calls per line at most the budget's; the fast and the general reading agree on a seeded
           log of odd heads; aliases agree with every tail spelled out on seeded trees; 100,000 files hold under 16 bytes each beside the set
Mutation:  build every alias; take the fast cut without its `ppid=` check; pass over a spine line that says a signal
Class:     product
Invariant: none; one reader, no shared state
Proof:     is this line's sandbox the one I know: the same text between ` element=` and the end of `inv=`, first read by the expression
Split:     with `UX-3782`
Question:  none
```
