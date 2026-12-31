# UX-4440: a process killed after an exec is counted once for each program it ran

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-3748`'s generated logs, round 359, 2026-12-30 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `tracer` · wrong-figure

**Guard:** `tests/unit/test_the_trace_reader_holds_its_properties.py`

## Motivation

`sh -c 'ld x'` execs in place: two STARTs of one pid and one `start=`. With its END, `stream_records` makes one record of them, `exec_chain` 2. Without it (killed, left by `_exit`, or the END was cut), it yields one open record for each START. The log needs no damage for this:

```text
START pid=5 .. start=77 cmd=sh -c x, START pid=5 .. start=77 cmd=ld x, END    process_count 1, open_count 0
the same two STARTs, no END                                                   process_count 2, open_count 2
```

Where the pid is used again before the log ends, the same two STARTs are one record already (`end-lost-pid-reused`).

With the real hook, `sh -c "exec python3 -c 'import os; os.kill(os.getpid(), 9)'"` gives `process_count` 2 and `open_count` 2; the same with `pass` for the kill gives 1 and 0.

How often a finished build meets it is not known. A whole freedesktop-sdk capture has 1,035 open records of 120,254, which bounds it. A capture that is cut off meets it at once: in the first 4 MB of three published ones (`native-trace.head.log`) 10 of 4,410, 5 of 2,856 and 4 of 3,607 records are such extras, every one a process still running there.

Medium by the group's rule, not by its own harm: `tracer` · wrong-figure is seen a second time here, and its line of round 261 waits with this row.

## Decomposition

surfaces: the last loop of `stream_records` in `tools/bst_native_build_tracer.py`, and the place it says for each record; `_ranked`, which orders the open ones
inputs: one START, a chain, a chain whose ppid changed under one start, the spine's own chain, one shard and several
gap: `_processes` in `tests/unit/test_the_trace_reader_holds_its_properties.py` models today's answer and names this row

## Decision

```text
Route:     as Required Fix has it. STARTs of one key with no END are one process: `_splits` closes the ones held when another `start=` comes, so a pid used again is another process
Rejected:  a mark on each extra record: every count would have to skip them
Files:     tools/bst_native_build_tracer.py
Size:      -1 line
Guard:     the generated-log test without its exception
Mutation:  the loop over each START put back
Class:     product
Invariant: every START is in one record, and a process is one record
Proof:     two STARTs under one key are one process: the hook writes both with its own `start=`. In a log without `start=` a pid used again under the same parent, both ENDs lost, is one record: nothing there tells the two apart
```

## Attacks

A breaker's pass over the built change, 2026-12-30. No High.

- **Held** - the generated logs' properties at 1,200 examples each, without the exception this row had
- Low, said in the Proof: without `start=` two processes of one pid and one parent, both ENDs lost, are one record

## Required Fix

One process without an END is one open record: its first image's start, its last image's command, `exec_chain` the count.

## Out of Scope

A pid the spine saw twice under one parent, which its log cannot tell from an exec (`UX-133`).

## Acceptance Test

The generated-log test with that exception taken out of its model. Mutation: the loop over each START put back.

## Outcome (round 366, 2026-12-30) — 🟢 Done

**Premise:** held. Each property of the trace reader now holds without the exception that this row had: two STARTs of one pid and one `start=`, with no END, are one open record with `exec_chain` 2.

```text
the two STARTs of the Motivation, no END    before  process_count 2, open_count 2    after  1 and 1
```

`tests/unit/test_the_trace_reader_holds_its_properties.py` at 1,200 examples a property, five properties: passed. Mutation: a record for each START put back, 4 of its 5 tests red.

### Deviation from the Required Fix

None. In a log without `start=`, written by an old hook, two processes of one pid and one parent that both lost their END are one record.
