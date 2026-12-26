# UX-3780: the report's log read slowed by half since round 178

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-1437`'s closing reading, round 326 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_whole_log_line_costs_one_look.py`

## Motivation

Round 178 brought the `Plane 2 report` row at 2M processes to 72.6 / 75.4 s. The same log reads 95.5 / 120.5 s on main (another host of the same class). One shard
of four at 248,545 processes, one core, `2a97919a1` (round 178's merge) against `e9256cf33`: the parse 3.3 s, now 5.2 s; the fold 0.8 s, now 1.40 s. Each fix
since then added a call to every line or every event: `_last_record` (`UX-1564`), `_in_range` (`UX-1682`), `_sandbox_of`'s general read, `posixpath.basename`
in the recc and slot-memory folds, which `UX-1431` had taken out of the other ones.

## Decomposition

surfaces: `tools/bst_native_build_tracer.py`, `tools/native_trace/recc_cost.py`, `tools/native_trace/slot_memory.py`
inputs: a whole line, a line two records share, a wrapped command's later lines, a head without `inv=` or with `inv=none`, a number out of range
track: bounded

## Required Fix

A whole line of the hook's own form is read without those calls; every other line takes the general path, and the report does not change.

## Out of Scope

The escape reader's second pass (`UX-3781`); the memory, and what the newer sections add (`UX-3782`).

## Acceptance Test

One shard's parse and fold CPU at 248,545 processes both drop against `e9256cf33`, the report's sha256 is the same, and the guard reddens when a call comes back.

## Outcome (round 326, 2026-12-26)

Both loops ask for a second ` pid=` before they call `_last_record`; `_ROUTED_HEAD` reads the hook's own head in one match and `_sandbox_of` keeps the general read;
`_in_range` is a plain loop; the two folds split the name with `rpartition`.

```text
one shard of four, 248,545 processes, CPU      parse    fold
2a97919a1 (round 178)                          3.3 s    0.8 s
e9256cf33                                      5.2 s    1.40 s
this change                                    4.5 s    1.27 s
```

About a third of what the parse lost is back, and a fifth of the fold's. **The row's wall does not show it:** three interleaved pairs at 248,545 read
12.4 / 13.7 / 15.3 s on main and 14.9 / 12.8 / 14.5 s here, the spread wider than the gain. Report sha256 `909b01e4767bfa7b` before and after.

| mutation | reddened |
|---|---|
| `_last_record` called on every line | the whole-line clause and the shared-line one, 3 failed |
| `_last_record` never called | the shared-line clause, 3 failed |
| the short route reads `inv=none` as an id | the route clause, 1 failed |
| the short route without the space after `inv=` | the route clause, 1 failed; green until a head without `cmd=` was added |
| the short route never matches | the short-route clause, 1 failed |
| no bound on the usage fields | the range clause, 4 failed |
| integer fields bounded as seconds | the range clause, 1 failed |
| `start=` not bounded | the range clause, 1 failed |
| the fold's name keeps the path | the basename clause, 4 failed |

**Deviation.** The rest of the loss is work the newer sections do for each record, not a repeated call; it goes with `UX-3782`.
