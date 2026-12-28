# UX-3381: the weekly mutation run reads no mutant of the largest modules

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-3380`'s second trial, round 296, 2026-12-24 | **Serves:** a session reading the mutation ledger | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_mutant_stays_inside_its_memory.py`

## Motivation

`mutmut` writes a copy of the whole function for each of its mutants into one file, so the file grows with the square of a function's length,
and every worker and every command a guard starts imports it. Run 51562380451, 25 min a shard, and the file each leaves here:

```text
module            source    mutated file   mutants read, in its share of the time
bga/cli.py        207 KB    30.0 MB        none of 8,466: 4,489 tests not reached
bga/findings.py   194 KB    29.8 MB        none of 7,620 in 13 min
```

The first import of the 30.0 MB one does not end in 70 s on an idle 4 vCPU container. These two and `tools/bst_native_build_tracer.py` (648 KB, a function of 765 lines) are where most of a week's changes land.

## Decomposition

surfaces: `tools/dev_mutation.py`
input classes: a module whose mutated file is small; one whose file is past a bound; one function past the bound alone
guards: a large module is read in part, and its row says which part

## Required Fix

Mutate a bounded part of a large module at a time, a different part each week, and say in its row how much of the module that was.

## Out of Scope

Splitting the modules themselves.

## Acceptance Test

`bga/findings.py` given 20 min reads mutants, its row names the part, and the next run takes another part.

## Outcome (round 342, 2026-12-27) — 🟢 Done

**Premise:** held; the lost run of the same morning read 0 of 8,558 in `bga/findings.py` and 0 of 20,026 in `tools/bst_native_build_tracer.py`, 20 min each.

### After

A module's weight is each line's bytes times the bytes of the function it is in, which is what `mutmut` writes. Above 100 M the module is read in parts of that weight, in order, a long
function cut where the weight says; `tools/dev_mutation_run.py` hands `mutmut` the lines through its own filter for covered ones.

```text
module                              whole    parts
bga/findings.py                     732 M    8
bga/cli.py                          683 M    7
tools/bst_native_build_tracer.py  5,378 M    55
bga/compare.py, tools/bga_view.py            5, 3
```

`python3 tools/dev_mutation.py --module bga/findings.py --budget 20`, 4 cores, 16 GB, then again with that row in the ledger and 8 min:

```text
| `bga/findings.py` | lines 1-944 of 4396: 144 of 1135 (out of its 20 min) | 118 | 26 | 97 | 14 | 10 |
| `bga/findings.py` | lines 945-1528 of 4396: 3 of 1059 (out of its 8 min) | 3 | 0 | 97 | 14 | 165 |
```

The part's file is 4 MB, compiled in 0.6 s, where the whole one is 30 MB. Its 97 guard files take seven of the 20 minutes before the first mutant.

A module read in part stays in the plan, touched or not, until its last line: Codex found on PR 580 that only a touched one went on.

On GitHub (run 52161146936, budget 25 min, four shards, all green; the run of the same morning lost all four runners):

```text
bga/cli.py       lines 1-690 of 5131: 73 of 1370
bga/analyzer.py  lines 1-680 of 2962: 89 of 520
bga/compare.py   lines 1-1342 of 2641: 829 of 2064
bga/blast.py     1939 of 1939
```

### Mutations verified red and reverted (8)

| # | mutation | reddened |
|---|---|---|
| P1 | the next run does not read where the last one ended | 1 failed, 8 passed |
| P2 | a part is cut at functions only | 4 failed, 5 passed |
| P3 | the row does not name the part | 1 failed, 8 passed |
| P4 | past the end it does not begin again | 2 failed, 8 passed |
| P5 | the lines are not handed to `mutmut` | 1 failed, 9 passed |
| P6 | a module read in part is planned only when touched | 1 failed, 10 passed |
| P7 | one read to its last line stays planned | 1 failed, 10 passed |
| P8 | a later whole reading does not end the parts | 1 failed, 10 passed |

### Deviation from the Required Fix

A part is not read to its end: `mutmut` takes the mutants with the cheapest tests first, and 991 of the 1,135 here were left. The next run goes on to the next part all the same, so that each part of a module is
seen in turn; the row says how many were read.
