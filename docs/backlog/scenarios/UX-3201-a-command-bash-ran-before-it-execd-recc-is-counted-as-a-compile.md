# UX-3201: a command bash ran before it exec'd recc is counted as a compile

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the breaker's code pass on round 283, 2026-12-23 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

bash execs the last command of `bash -c 'A && recc ...'`. The recc keeps the shell's pid and its start, so `A` is a child of the recc
in its window and reads as a compile run. A Makefile with `SHELL=/bin/bash` and `@mkdir -p d && $(RECC) gcc ...`, real recc 1.4.7, six
hits:

```text
m_only 0, compile_runs 6, avoided_cpu_us 8949     (that is mkdir's CPU)
tree and metrics disagree: m_only-hits=-6 vs execute_remote=0, compile_runs=6 vs execute_local=0
```

## Decomposition

surfaces: `ReccCost.stats` and `_classify` in `tools/native_trace/recc_cost.py`
inputs: `mkdir`, `gcc --version` and a compile before the recc; a shim driver under any name, which stays a run
journey: read the recc block of a Makefile that sets SHELL to bash
gap: a run is any child, not the recc's command
track: bounded

## Required Fix

A child that began before the recc's own exec is outside CPU, not a run. The trace holds the exec's time, or the child's name against
the recc's command stands in for it.

## Out of Scope

`blocks_due` (`UX-1988`), which already asks for the command.

## Acceptance Test

The six hits read `m_only` 6 and `compile_runs` 0, and a mutation counting every child reddens it.
