# UX-3200: two sandboxes of one shim pid read as one outside the recc block

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the breaker's design pass on round 283, 2026-12-23 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/bst_native_build_tracer.py` · identity

**Guard:** `tests/unit/test_two_sandboxes_of_one_pid_are_two_everywhere.py`

## Motivation

A capture whose host reuses a shim's pid has two sandboxes with one `inv=`. Since `UX-1973` the `recc` block tells them apart by the
row's `started_monotonic`. Every other fold still keys on the pid: under a project-wide `build-root` both sandboxes' processes read as
the build root's name, where before they all read as the last row's element. Both are wrong. In
`tests/unit/test_a_recc_counter_lands_on_its_own_sandbox.py`'s collision fixture:

```text
recc         a.bst 3 invocations, b.bst 6
by_element   {"buildstream-build": 29}
```

## Decomposition

surfaces: `Plane2Fold`'s naming of a record, `_without_the_shared`, `_reused_shim_pids` in `tools/bst_native_build_tracer.py`; the
opens, the cpu windows and `sandbox_daemons`
inputs: two and three sandboxes of one pid, named by commands, by project and by neither; rows older than `started_monotonic`
journey: read a long capture on a host with a small `pid_max`
gap: a sandbox's identity is a number that comes back
track: judgement

## Decision

`Route:` rename at the input, not at each fold. The shim's rows say when each sandbox of a pid began (`started_monotonic`, the hook's own clock). When a
pid has several rows and every one has it, the first is `PID.1` and the next `PID.2`: a record takes the id of the last row that
began at or before its own `ts`, and keeps the bare pid when it is older than all of them. The rows, the trace records, the opens blocks and the CPU samples are renamed where each is read, so every fold
keyed on `inv` sees two sandboxes. The opens have no clock: a block takes the id of the `START` or `END` of its `inv` last read before it. With
no pid shared, nothing is renamed and no reader does more work.
A name is not guessed: the correlation by start time is not asked for a renamed sandbox, since a long queue moves both. One without a name of its own
reads as any sandbox that nobody could name does.
`Rejected:` a window lookup in each fold: nine of them, and the tenth is the next row. A name from time alone: `UX-1973` measured it wrong.
`Files:` `tools/bst_native_build_tracer.py`, `bga/disclosure.py`
`Guard:` `tests/unit/test_two_sandboxes_of_one_pid_are_two_everywhere.py`: the collision fixture, two and three sandboxes, one worker and several
`Mutation:` name a record by its pid alone; swap the ids; skip each of the opens, the samples and the daemons; rename a row without a clock
`Class:` product
`Invariant:` a record belongs to exactly one sandbox, the one whose window holds it, in every block; a report with no shared pid is byte for byte what
it was; the shard count changes nothing
`Proof:` the collision fixture's report on the base and here, block by block, and a golden capture's report compared byte for byte

## Attacks

- High: pairing, durations, the pool's reads and the opens all run before the rows are read. Taken: the rows are read first and every worker gets the windows.
- High: the `recc` block and the escapes key on the raw pid. Taken: `recc` gets the same windows by their new ids; the escapes read the raw log
  themselves and stay on the pid.
- High: a CPU sample is stamped before the rows are read, so the first one of a new sandbox can predate its row (26 of 40 when the row lands between).
  Taken: a sample within 20 ms before a row is that row's; the shim's own start takes longer than that after the earlier sandbox ended.
- Medium: what names a sandbox, in order: its commands, its project, a tag that is a known element. Then none, as for any sandbox nobody could name.
- Medium: a record before the first row belongs to none of them. Taken: the ids are `PID.1`, `PID.2`, and the bare pid is a sandbox whose own row was lost.
- Medium: a forged later row splits a live sandbox. Out of scope with every other row that lies. `bga_timeline` reads the raw log and is not changed.

## Required Fix

A record is named by the row whose window holds it, once, before any fold reads it.

## Out of Scope

The `recc` block (`UX-1973`).

## Acceptance Test

The collision fixture reads a.bst and b.bst in every per-element block, and a mutation naming a record by its pid alone reddens it.

## Outcome (round 299, 2026-12-24) — 🟢 Done

**Premise:** held.

### The gap, measured

```text
two and three sandboxes of shim pid 7, one build root, on 5c050cb6e
by_element      {"buildstream-build": 7}
the guard       9 failed, 6 passed
```

### After

```text
the same captures
by_element      {"a.bst": 3, "b.bst": 4, "c.bst": 5}
every block     equal to the report of the same capture with a pid per sandbox, on one shard and on three
no shared pid   test_the_fold_merges_from_sandbox_shards.py's capture, report sha256 a84fcec0741a99a7 on both trees, 1 and 3 shards
```

### Mutations verified red and reverted (18)

| # | mutation | failed |
|---|---|---|
| M1 | a record named by its pid alone | 9 |
| M2 | the ids swapped | 8 |
| M3 | the opens skipped | 4 |
| M4 | no instant kept for a block of opens | 4 |
| M5 | the samples skipped | 4 |
| M6 | no tolerance before a row | 4 |
| M7 | the daemons joined by the bare pid | 4 |
| M8 | the workers told nothing | 2 |
| M9 | a nameless sandbox named by its start | 2 |
| M10 | the raw bytes of a name lost | 1 |
| M11 | a forged id raises | 1 |
| M12 | windows asked for with no shared pid | 1 |
| M13 | two roots' samples in one curve | 4 |
| M14 | a pid with a clockless row split | 3 |
| M15 | a failed fold redone without the windows | 1 |
| M16 | a failed parse redone without the windows | 1 |
| M17 | two rows with no id split | 1 |
| M18 | a daemon's counters never on a tagged sandbox (`test_a_recc_counter_lands_on_its_own_sandbox.py`) | 2 |

### Deviation from the Required Fix

None. `cpu_time.per_element_series` keeps the name the sampler wrote, under a project-wide build root that root's, as with a pid each.
