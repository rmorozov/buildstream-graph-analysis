# UX-3084: one of a hundred short spinners ends with no window

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-2283 | **Found by:** CI on PR 496, 2026-12-23 | **Serves:** R4 | **Topic:** guards | **Area:** tools/native_trace | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_process_wall_splits_into_run_queue_and_blocked.py`

## Motivation

`suite (3)` on 7ffbe9ca4 (job 158930090944), 1 of 4,811: the hundred spinners of 6 ms beside four neighbours on two CPUs left 100 END
lines, 99 with the run, queue and span words. The pull request does not touch `hook.c` or the test. One sighting; here 0 of 22 runs
beside other work, and 0 of 8 in the lane's container.

Likely, read and not forced: `take_snap` refuses after its tries when it is preempted between two reads of `/proc/self/schedstat` that
must agree, and the test allows no refusal on a host busier than its own four neighbours.

## Decision

```text
Route:     the refusal was not met by preemption here: 0 retries in 4,556 processes of 6 ms beside four neighbours on two CPUs, so a third
           try refused by chance alone is out of reach, and what CI met is not known. So END says which it was: ` sched=moved` (off the
           CPU at every try), `unread` (a reading refused, malformed or 0, or none taken at START), `other` (the group's CPU, a clock or a namespace moved).
           Only of a process alone in its group. Eight tries for three, and a reading of 0 ns, not folded in yet, is tried again rather than refused at once.
           The cell allows two `moved` of a hundred, warns when it sees one, and reds on every other missing window.
Files:     tools/native_trace/hook.c, tools/bst_native_build_tracer.py, bga/anonymize.py, tests/unit/test_a_process_wall_splits_into_run_queue_and_blocked.py
Size:      ~25 lines of C
Guard:     a wait or an arrival planted across each clock read reads `moved`, `0 0 0` and a malformed file `unread`
Mutation:  the reason gone; `moved` for every reason
Class:     product
Invariant: END's window words are all there, or END says why not
Proof:     "why is there no window?" - the branch that refused it
Split:     one track, with UX-3100
Question:  none
```

## Decomposition

surfaces: `take_snap` in `tools/native_trace/hook.c`, the test's count
input classes: no preemption between the reads; one on every try
guards: a refusal is told apart from a word that is wrong or lost

## Required Fix

Force the refusal first. If that is the cause, either the hook's reading survives a preemption or the test bounds how many refusals a
busy host may give, and says so when one is seen.

## Out of Scope

The words' values (`UX-2283`).

## Acceptance Test

With a stall planted between the two reads the cell's verdict names the refusal, and a hook that drops the words for another reason
still reds it.

## Outcome (round 286, 2026-12-24) — 🟢 Done

**Premise:** not held: `take_snap` was not seen to give up for preemption, 0 of 4,556 processes beside four neighbours on two CPUs, so what CI met
is still not known. The next sighting names itself.

### The gap and the close, measured

```text
END with no window words                    main        here
a wait or an arrival on every try           silent      sched=moved
no file, `0 0 0`, malformed                 silent      sched=unread
the time namespace moved                    silent      sched=other
```

### Mutations verified red and reverted

| mutation | reddened |
|---|---|
| no reason said | 7 cells of the absent, malformed and moved readings |
| `moved` for every reason | 5 cells of the absent and malformed ones |
| the word unknown to either parser of the reader | the 5 cells of the absent and malformed ones |
| `other` not said | `test_a_time_namespace_that_moved_gives_no_words_and_an_absent_one_moves_nothing` |

**Deviation:** the cell lets two of a hundred say `moved`, and warns; a reading of 0 ns is tried again, and eight times for three, which no guard forces.
The verifier found that the reader stopped at the new word and lost the command and the start time after it; it steps over it now.
