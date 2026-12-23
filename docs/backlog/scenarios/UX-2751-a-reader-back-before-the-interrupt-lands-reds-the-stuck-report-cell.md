# UX-2751: a reader back before the interrupt lands reds the stuck-report cell

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward, main's CI at `d2ddebae6`, test (3.12), 2026-12-23 | **Serves:** a session reading a red main | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_dead_stream_never_changes_an_interrupts_status.py`

## Motivation

`test_a_ctrl_c_that_cuts_a_stuck_report_still_says_so` sends SIGINT, sleeps one second and reads the pipe. Job 158293517549
redded on it after a merge that changed two backlog files and no code. The test assumes the interrupt has landed by then.
When the reader is back first, `Quiet.write` finds the pipe writable, raises without `_stalled`, and no line names the reader:

```text
the sleep after the signal, in a copy of the cell, on a container:
0 s     2 of 2 red      0.02 s, 0.1 s, 0.3 s     6 of 6 green
```

In that order the 300,000-byte report is not printed either. The capture says its post-processing was interrupted and
where the report is on disk, but not that standard output lacks it.

## Decomposition

surfaces: the cell's wait; `Quiet.write`'s `KeyboardInterrupt` branch in `tools/stdio_sink.py`
input classes: the reader back after the interrupt; before it; never
gap: a longer sleep would hide the order instead of deciding it
track: judgement

## Required Fix

Decide what a report cut by an interrupt says when its reader is already back, and have the cell wait for the interrupt
to land instead of for one second.

## Out of Scope

The two-second allowance a stalled reader gets.

## Acceptance Test

Both orders are cells of their own and neither depends on a sleep; green 20 times out of 20 beside a load of twice the
host's cores.
