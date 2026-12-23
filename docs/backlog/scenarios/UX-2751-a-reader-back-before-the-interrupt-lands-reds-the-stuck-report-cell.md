# UX-2751: a reader back before the interrupt lands reds the stuck-report cell

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward, main's CI at `d2ddebae6`, test (3.12), 2026-12-23 | **Serves:** a session reading a red main | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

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

## Decision

**Invariant:** when an interrupt leaves standard output short, the capture says so, whichever came first, it or the reader.

A report cut with its reader back is as short as one cut with the reader gone, so it is said too, with its own reason: "an
interrupt came in a write". `Quiet` remembers that an interrupt left a write, and nothing about its bytes.

```text
Proof: a buffered stream whose raw write raises keeps its older bytes and drops those in hand, so neither what it sends
       next nor its success tells what is missing: any write an interrupt left is said, for good.
Proof: the whole of `write()` is inside the `try` that remembers, so a raise beside the send is remembered too, and a write
       another thread is in, or one refused for its argument, is not.
Proof: a kept buffer is sent again from its first byte, so the line says a part may be there twice.
```

The first version kept the cut bytes and went on from where they stopped. The breaker lost a report behind a kept line, and
bytes of another print that began the same way.

## Outcome

The cells wait for a marker the program writes when the interrupt has landed. No cell sleeps.

```text
the reader back after the interrupt     "its reader stopped reading"                    as before
the reader back before it               nothing said, 300,000 bytes missing             now said, once
a line kept in the buffer, then a cut report (breaker)      silent, the report missing      now said
pytest -k cut, 20 times beside 8 busy processes on 4 cores  20 of 20 green
```

| mutation | reddened |
|---|---|
| the interrupt not remembered | 6 of 8 |
| only the send inside the `try` | 1 of 8 |
| a write said while it is under way | 1 of 8 |
| the loss is not said | 6 of 8 |

**Not covered:** the first bytecodes of `write()` before its `try`: an interrupt
there loses an unbuffered print, or repeats a buffered one, unsaid: 2 of 65 check points, and 47 of 65 on main.
