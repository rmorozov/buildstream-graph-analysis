# UX-2632: a torn last row in the invocation log kills the whole report

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** UX-2440's design pass (attack 14), 2026-12-22 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`load_and_summarize` on an invocation log whose last row is cut raises `JSONDecodeError`, so a capture whose shim was
killed mid-write, or whose disk filled, loses its whole Plane 2 report. The samplers' readers beside it already skip a
torn line.

## Decomposition

surfaces: the invocation log's reader in `tools/bst_native_build_tracer.py`
inputs: a torn last row, a torn middle row, a log that is empty, a log that is whole
gap: one reader of a line-per-write log that does not tolerate a torn line

## Required Fix

The three reads of that log in `tools/bst_native_build_tracer.py` (lines 2695, 10674, 10691) skip a row they cannot parse and the report counts the rows skipped.

## Out of Scope

How the shim writes its row.

## Acceptance Test

In the container: a log with a torn last row gives the report of its whole rows and says one row was unreadable; a
mutation that lets the error out reddens it.
