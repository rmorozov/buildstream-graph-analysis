# UX-3381: the weekly mutation run reads no mutant of the largest modules

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-3380`'s second trial, round 296, 2026-12-24 | **Serves:** a session reading the mutation ledger | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names it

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
