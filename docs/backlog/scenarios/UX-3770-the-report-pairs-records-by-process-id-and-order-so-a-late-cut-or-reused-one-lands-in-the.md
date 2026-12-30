# UX-3770: the report pairs records by process id and order, so a late, cut or reused one lands in the wrong place

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 325, joining Lows of one cause by the owner's rule of 2026-12-26 (`UX-3751`) | **Serves:** R1, R2 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `tracer` · wrong-figure, `tracer` · wrong-element, `tracer` · lost-data

**Guard:** `tests/unit/test_a_record_is_joined_by_its_start_not_its_order.py`

**Raises:** `tools/bga_timeline.py`, `tools/bst_native_build_tracer.py`, `tools/native_trace_to_chrome_trace.py`: the first process by the kernel's start time is watched where the log is read, and handed to both timelines.

## Motivation

The readers join a START, an END, opens and a sandbox by pid and by the order of the lines. A START that is printed late shifts the timeline, opens before a sandbox's first START go to the sandbox before it, and a process that leaves by `_exit`, as lld does, never says what it opened. The hook writes `start=` since `UX-1864`, and only some joins read it.

The lines that wait with it: `dev_lows.py --group tracer wrong-figure`, `dev_lows.py --group tracer wrong-element`, `dev_lows.py --group tracer lost-data`.

## Joined

Closed into this row in round 325; each file keeps its case and its reading.

- [`UX-1687`](UX-1687-a-killed-in-driver-clang-stays-open-and-a-reused-pid-drops-it.md) a killed in-driver clang stays open, and a reused pid's -cc1 child drops it from the count. *Seen again: open driver record matches any later same-pid cc1 child.*

## Decomposition

surfaces: `load_records`, `SubtreeCost`, the opens pass in `tools/bst_native_build_tracer.py`; `tools/native_trace_to_chrome_trace.py`; `tools/native_trace/slot_memory.py`
inputs: each joined row's case and each line of the group
track: judgement: one cause, so one design first; a case that turns out to have another cause leaves the row

## Decision

```text
Route:     the spine's record joins the hook's where either their starts or their last images lie within a second: the hook misses a
           static first image, and then its START is the exec's
           a record that never closed ends where the next holder of its pid began (`end_bound_ts`), in the driver's count and in the
           links' memory bounds as in the rest of the report
           the timeline's anchor is the element's first process by the kernel's `start=`, not by the instant its line was written
Rejected:  a key of pid and `start=`: the spine writes no `start=`, and logs of older hooks have none
           moving every record's start to `start=`: it counts 10 ms ticks, so short processes would lose their order
Files:     tools/bst_native_build_tracer.py
           tools/native_trace/source_subtree.py
           tools/native_trace/slot_memory.py
           tools/native_trace_to_chrome_trace.py
           tools/bga_timeline.py
           tests/unit/test_a_record_is_joined_by_its_start_not_its_order.py (new)
Size:      about 50 lines, 110 of tests
Guard:     the new file: one cell for each wrong join, and one beside it that must stay apart
Mutation:  the second image not compared; any distance joins; joined past its end; each bound dropped; the line's own instant kept; a suspend read
Class:     product
Invariant: one process is one record, and its CPU counts once
Proof:     may two processes of one pid be joined: only with their starts or their last images within a second, as before for the starts;
           a record that began after the other ended is not joined by its last image
```

## Attacks

A breaker's pass over the code, 2026-12-30: no High. "Changed" is the design's answer above.

- a pid used again within a second of a static image's exec: the next process's CPU went to the one before - failed, changed
- the same with the first process killed, so that the spine writes no END - failed, changed: it ends where the pid is used again
- a suspend in the anchor element: its first start moved by the time asleep - failed, changed: only the first 5 s of lines are read; one within them still moves it, kept
- a second process of a pid in a nested pid namespace, beside a clang that runs `-cc1` as a child: one compile counts twice - failed, kept: it takes both at once
- the 10 ms tick: the first start up to 8.5 ms before the fork, in 11 of 150 runs - failed, kept: no reader sees it
- serial beside 2, 3 and 7 shards on 793 sandboxes, and packed beside plain records: equal - held

## Required Fix

Every join reads the pid with its start time. A record that cannot be joined is counted and named.

## Out of Scope

A case that only a contrived program meets: it ends as dropped with that reason (`dev_lows.py --end`).

## Acceptance Test

Each case of the group: the right element, or a count that says how many records were not joined. Mutation: the start time left out of one join.

## Outcome (round 353, 2026-12-29)

The gap, each case run on `79eccb311` and on this tree:

| case | before | after |
|---|---|---|
| hook and spine, a static first image over 1 s before its exec | two processes, **4.0 s of CPU for 2.0 s** | one, 2.0 s |
| a killed in-driver clang, its pid used again (`UX-1687`) | 1 compile | 2 |
| a killed shell's pid used again by a link | 1 of 2 links bounded, no flags named | 2 of 2 |
| a first START line written 1.46 s late | every Plane 2 slice 1.46 s late | in place |

**How often.** The double count: 0 of 127,632 processes in the one published freedesktop-sdk capture that has the spine (run 32223468993). A first line is late in every real log read, 14 to 20 ms, and 164 ms for one element, so the timeline moves by that much.

The reports of two real logs are the same before and after, except for the two keys that `UX-4320` adds.

**One written log changes too.** In `test_the_records_parse_in_pid_shards`' log, with no `start=`, a killed process's pid is used again and the hook's record spans both. The spine's record of the second one stood beside it, so its CPU counted twice; now it is joined. The killed one stays unseen, as `start=` alone can tell it.

**Mutations**, 8, each red: a killed process's end not read; the second image not compared; any distance joins; joined past its end; a suspend read; the driver's bound dropped; the link's bound dropped; the line's own instant kept.

**The other lines of the group** ended in [round 353's list](../low-ends/round-353.md): one was fixed by `UX-3292` already, five are dropped with their reasons, and four have another cause and wait on.

**Deviation:** the spine writes no `start=`, so that join compares two instants of one clock instead.
