# UX-3230: a stderr that nobody reads holds a stopped capture for ever

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 285's second breaker pass, 2026-12-24, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/bst_run_wrapped.py` · failed-write

**Guard:** `tests/unit/test_a_stalled_reader_costs_a_stop_a_bound.py`

## Motivation

`_to_stderr` is a blocking write. With stderr a pipe that is full and whose reader is alive and does not read (a stopped `less`, a
hung log collector), one SIGTERM to a capture whose script waits for `bst build &` ends the build 2 s later, and the capture itself is
still there at 70 s, on main `68951f237` too (`ERR=block SIG=15 b.py TREE bg_wait`).

## Decomposition

surfaces: `_to_stderr` and its callers in `tools/bst_run_wrapped.py`
input classes: stderr a full pipe with a live reader, a stopped terminal, a file; before a signal, in a stop
gap: the wrapped log waits for room or a signal (`_Log`), bga's own lines wait for room alone

## Decision

```text
Route:     a stalled reader is owed the minute only for stdout's file, which has the report. Another one
           waits STALL_S at a time. While a capture stops its shim's echo waits STALL_S too: one behind (`bst build &`) gets no signal that says so.
Files:     tools/stdio_sink.py, tools/capture_owner.py, tools/bst_run_wrapped.py, tests/unit/test_a_stalled_reader_costs_a_stop_a_bound.py
Mutation:  every file owed; the shim's echo unbounded
Class:     product
Invariant: a stop waits at most STALL_S for each reader; stdout's reader is owed the report for REPORT_S
Proof:     the owner's `stopping`, `ending` (the capture's own mark on disk) and the file's dev:ino
```

`2>&1 | less` keeps its minute: there stderr is stdout's file.

## Attacks

First pass, on `e72b7c8b2`.

1. Medium: a stderr that paused for 2 s was muted for good, and the line that says the build is partial was lost where main printed it. It is muted for the
   stop alone now, and tried again after it: a pause of 2.5 s and of 5 s keep the line.
2. Suspect, kept: a stderr opened through `/dev/tty` is another file than stdout's terminal, and is owed no minute.

Second pass, on `95293eb00`.

3. Low, kept: a stderr that pauses for more than about 6 s in all loses the partial-build line. More room than that is no bound of seconds.

## Required Fix

A line of bga that stderr has no room for costs a stop no more than a bound, and is dropped after it.

## Out of Scope

The echo of the build's own output, which waits on purpose (`UX-1931`).

## Acceptance Test

The command above ends within 10 s of the signal with the exit status they have when stderr is read (container).

## Outcome (round 304, 2026-12-24) — 🟢 Done

**Premise:** held.

### The gap and the close, measured

The fake `bst`, a script, stderr a full pipe with a live reader that does not read, from the signal to the exit
(`ERR=block SIG=15 b.py TREE bg_wait`, `path`; `mute.py TREE split 2.5`):

```text
                             main dd13dd959          here
`bst build & wait`           still running at 90 s   6.7 s, 143 and 130
`/path/bst build`            64.7 s                  4.4 s
stderr back after 2.5 s, 5 s the partial-build line  the partial-build line
```

### Mutations verified red and reverted

| mutation | reddened |
|---|---|
| every file owed the minute; the shim's echo unbounded | `test_a_full_stderr_holds_a_stopped_capture_for_seconds` |

### Deviation from the Required Fix

None; the guard's bound is 25 s for a loaded runner. `2>&1 | less` keeps its minute: there stderr is stdout's file, which has the report.
