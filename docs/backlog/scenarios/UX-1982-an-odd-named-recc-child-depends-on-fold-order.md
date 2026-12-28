# UX-1982: an odd-named recc child is kept only when its recc was folded first

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** brk400 on #400's caught-up head 8766f8d6, 2026-12-07 (/mnt/project-files/steward-breaker-2026-12-04/brk400/REPORT.md) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_recc_fold_conserves_cpu_in_any_shard_split.py`

**Invariant:** the fold's answer does not depend on the order or the shards its records came in.

## Motivation

brk400 suspect 1, at the API: a toolchain_params shell-shim child of recc, folded in start order, reads passthrough 1 and 22000 us. In exit order, or as two shards (child first or recc first), it reads passthrough 0, with the CPU in outside. `invariant_holds` stays True, so the CPU is misfiled, not lost. End-to-end `load_and_summarize` folds in start order and was correct. A log whose inv=none merge splits a recc from that child is not yet built.

## Decision

```text
Route:     `add` keeps every record that is not a compiler's or a recc's and whose parent is no recc seen yet, and `finish`
           keeps those whose parent, by ancestry in its window, is a recc. Keeping them costs a tuple a process, so the tracer
           says `ReccCost(start_order=True)`: its shards hold whole sandboxes in start order, where a parent comes
           first, and nothing is kept.
Rejected:  Keeping them always: about 250 bytes for each process of a build that may have no recc.
```

## Decomposition

Surfaces: `tools/native_trace/recc_cost.py`. Input classes: the four fold orders brk400 tried; the shard test's splits.

## Attacks

- Low (code): a pid with two recc records, the first folded starting later, dropped a child between them in start order alone.
  Fixed: the earliest start decides.

## Required Fix

Decide an odd-named child's run membership in `finish`, from ancestry, as a cc-named child already is.

## Out of Scope

Anything outside the recc fold and its sidecar.

## Acceptance Test

The four orders give passthrough 1 and 22000 us, and a mutation that decides membership at add time reddens it.

## Outcome (session, 2026-12-23)

**Premise:** held.

### After

200 seeded worlds, each in a random split and order, read as the whole in start order. The breaker's own 12,138 worlds with a
known answer read right, bash-exec'd reccs included.

### Mutations verified red and reverted (3)

| # | mutation | reddened |
|---|---|---|
| M1 | decided at add | `test_a_pid_with_two_recc_records_keeps_the_child_of_the_earlier_start` and 3 more |
| M2 | no ancestry in finish | `test_any_shard_split_conserves_cpu_and_classes_every_invocation` and 1 more |
| M3 | first start kept | `test_a_pid_with_two_recc_records_keeps_the_child_of_the_earlier_start` |

### Deviation from the Required Fix

None.
