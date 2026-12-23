# UX-3001: a refused record that no later process of its sandbox follows is never said

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-2680 | **Found by:** `UX-2680`'s design, round 271, 2026-12-23 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`UX-2680` leaves a mark (the owner's execute bit) on `opens-seen-<invocation>` when a block is refused, and the sandbox's next
block says so in the log. When the disk stays full until that sandbox ends, no block follows: the mark is still on the file and
nobody reads it, so the element's read set is taken as whole. A START or END refused whole with `--trace-opens` off leaves no
mark at all.

## Decomposition

surfaces: the end of `run_traced_build` in `tools/bst_native_build_tracer.py` (the scratch still exists); `write_trace_line` in `tools/native_trace/hook.c`
inputs: a mark left behind, one already said, none; a START refused with opens off
gap: the hook can only speak through the disk that refused it

## Required Fix

The tracer reads the marks left on the tables before it drops its scratch, and counts each as a cut block of that sandbox's
element. A refused START or END is counted the same way.

## Out of Scope

What a block that landed says (`UX-2680`).

## Acceptance Test

A fake build whose last process has its block refused: the element is withheld from declared-vs-used and `unreadable` names it.
A mutation that ignores the mark reddens it.
