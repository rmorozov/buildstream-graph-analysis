# UX-3293: the opens reader pays per process and per staged file

**Priority:** Medium | **Status:** 🟢 Done | **Found by:** round 291, the breaker's second pass on UX-1802, and round 274's | **Serves:** R3 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `tracer` · slow

**Guard:** `tests/unit/test_the_opens_pass_reads_a_line_once.py`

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
           `element=E inv=I` text was read before, with `ppid=` and `ts=` in place, is cut by its words; any other takes the expression as today
           and its sandbox is then known. A capture with a shared shim pid always takes the expression
Aliases:   a dependency's files read backwards in order, and the hashes of their last directory and name, sixteen bytes a file. A consumer's unknown
           paths are grouped by the same two once; where the files share them, the smaller side asks: the files spell their tails, or each path is
           found by bisection from its end. All of a dependency's files
           stay, not the filed "only the consumer's names"; what is bounded is what each file costs
Numbers:   a pid, a counter or an image past 64 bits is the largest that fits, so a garbled line costs no report
Rejected:  hash runs alone, each path cut and bisected per pair: 10 to 36 times the CPU (built, then attacked)
           a set of only the consumer's names: rebuilt per consumer, and 500 consumers of one large dependency scan it 500 times
Files:     tools/bst_native_build_tracer.py
           tests/unit/test_the_opens_pass_reads_a_line_once.py (new)
Size:      about 110 lines
Guard:     the new file: no expression per START or END on a plain log and calls per line at most the budget's; the fast and the general reading agree on a seeded
           log of odd heads; aliases agree with every tail spelled out on seeded trees; 100,000 files hold under 20 bytes each beside the set
Mutation:  build every alias; take the fast cut without its `ppid=` check; pass over a spine line that says a signal
Class:     product
Invariant: none; one reader, no shared state
Proof:     is this line's sandbox the one I know: the same text between ` element=` and the end of `inv=`, first read by the expression
Split:     with `UX-3782`
Question:  none
```

## Attacks

A breaker's pass over the design and its prototype, 2026-12-26: one new High. "Changed" is the design's answer above.

- `OPENS pid=` of 2^64 and a START pid of 4,400 digits: the report is written - failed with `OverflowError`; changed (`Numbers:`)
- a known sandbox's head whose second word is not `ts=`: read as the expression reads it - failed; changed (`Line:`)
- tabs, `\x0b`, a no-break space, repeated or missing fields: main's reading - 14 of 6,000 seeded logs differed; changed, the words are cut as `\s` cuts them
- `src=spine`, `exit=signal:` or `inv=` inside `cmd=`: main's reading - held
- 100,000 files sharing their last two components, 200 opened paths: near main's cost - 11.3 s, then 0.10 s once a run is asked for all its paths together
- seeded trees with empty, repeated and accented names: every alias main finds - held, 3,000 trees
- pages of 128 pids where pids are sparse: 701 bytes a pid against 73 - changed to pages of 32

The built change was attacked three times: no High.

- 1,000 consumers of 10 dependencies, 1,500 unknown paths each: base's cost - failed, 44.3 s against 3.6 s; the paths are grouped once a consumer
- the grouped form, 30 consumers of 50 dependencies, each with 5,000 `lib/index.js` of its own - failed, 10.3 s against 0.3 s; the smaller side asks, 0.22 s against 0.14 s
- two images of one pid whose counters add past 64 bits - failed with `OverflowError`; the sum is clamped as each number is
- `dropped=` of 22 digits, all but one a leading zero: 5 - failed; the zeros go first
- 500,000 files of one consumer's own: base's memory - failed, 448 MB against 188; a path alone has no set now, 45 MB beside base's 14 for that step
- damaged heads, 20,000 logs - 394 differed (`START  id=4`, a tab for a space), found by the verifier; both are now asked, 0 differ
- 60,000 seeded trees and 60,000 torn or spliced logs against base - held

## Outcome (round 331, 2026-12-26) — 🟢 Done

**The gap and the close, measured** (`docs/audits/data/round-331/budget_slopes.py`, `report_memory.py`):

```text
                                                       base            this
expressions per START or END, plain log                  1               0
calls a process, opens reader                        143.6           125.7
peak of the opens reader, 2M processes            2,270 MB          704 MB
aliases of a dependency, bytes a file          about 520 (471 MB / 900,000)   under 20
```

CPU of `compute_declared_vs_used`, seconds, base and this:

```text
300 consumers, 10 dependencies, 1,500 unknown paths each              0.36    0.51
30 consumers, 50 dependencies, 5,000 `lib/index.js` of their own      0.14    0.22
20 consumers, 10 dependencies of 3,000 `lib/index.js`, 5,000 paths    0.44    2.3
```

The strings that made it faster are the memory that this row was filed for. The report is the same on every log compared.

### Mutations verified red and reverted (20)

Each reddens the file that `Guard:` names.

- every alias built
- the head's place not checked
- `ppid=` not checked
- a spine line that says a signal passed over
- a sandbox read before its first instant is known
- words cut without `ts=`
- pids not digits
- a number not clamped
- a sum of two not clamped
- leading zeros counted
- a head that does not begin `START pid=`, or with a tab between its words, cut by its words
- a set for every path a consumer opened; the second of two names of one hash dropped
- every spelling kept beside `_Aliases`
- each path asked of every dependency
- the smaller side never asks
- a run read to its wrong end
- a path with no root asked
- a file's tails cut to one

### Deviation from the Required Fix

It asks for an alias set of the consumer's names alone. That set is built again for each consumer, and 500 consumers of one large dependency scan it 500 times;
so all its files stay, at a bounded cost each. A block of one path still costs seven times a path of a long block; with three smaller costs it is
[`UX-3860`](UX-3860-four-readers-of-the-report-still-pay-more-than-once-for-a-line.md). A pid or a counter past 64 bits reads as the largest that fits.
