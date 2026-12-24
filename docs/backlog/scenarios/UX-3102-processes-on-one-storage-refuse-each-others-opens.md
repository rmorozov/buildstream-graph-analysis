# UX-3102: processes on one storage refuse each other's opens

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 280's breaker, second sighting of its file and class (`UX-2414`), 2026-12-23 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/native_trace/hook.c` · identity

**Guard:** `tests/unit/test_a_traps_handler_that_leaves_keeps_its_exit.py`

**Invariant:** a path the program opened is in the log, or the log says a block or a path was lost.

## Motivation

Three processes made by a raw `clone(CLONE_VM)` on one thread-local storage take one another for a handler inside the hook: 61 to 161 of
6,000 relative paths a run are refused, all in `dropped` (main loses 1,361 to 2,948, unsaid); two lose none. A fork child that opens
only in a trapped call's handler and exits there loses its paths, and with no sandbox table nothing says so: 200 of 200, on main too.

## Decision

`UX-3100`'s, points 3 and 4.

## Decomposition

surfaces: `enter_block`, `read_cwd`, `leave_window` in `tools/native_trace/hook.c`
inputs: three and more sharers, absolute and relative; a child that exits inside a handler, with and without a table
gap: an element is called untrusted for reads that nothing stopped

## Required Fix

A sharer is told from a handler, and a child's count reaches the log.

## Out of Scope

Main's own loss, closed by `UX-3011`.

## Acceptance Test

Three sharers of 2,000 relative opens each lose none in 10 runs; the child without a table is said.

## Outcome (round 286, 2026-12-24) — 🟢 Done

**Premise:** held. The sharers' losses were the found word, held for microseconds by another process.

### The gap and the close, measured

```text
                                                     main              here
three sharers, 2,000 relative opens each             126 refused       0 in 10 runs, and in 9 more beside four busy loops
a child that opens only in a trap's handler, no      exit 159,         exit 161, said by the
  table                                              unsaid            parent's next block
```

### Mutations verified red and reverted

| mutation | reddened |
|---|---|
| no wait for the word | `test_three_processes_on_one_storage_lose_no_relative_path` |
| no shared page | the same, and `test_a_child_that_opens_only_in_a_traps_handler_is_said[no table]` |
| a first window in the handler | the same, both |

**Deviation:** the wait has an end, some 25 ms in the life of a family of processes; after it a sharer is refused and said, as on main.
Without a table a loss after the family's last block stays unsaid.
