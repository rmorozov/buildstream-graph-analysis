# UX-3013: a filter that refuses one of the hook's calls ends the step

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 274's breaker, second sighting of its file and class (`UX-2414`), 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/native_trace/hook.c` · unrun-mode

**Guard:** `tests/unit/test_the_doctor_names_the_calls_the_hook_makes.py`

**Invariant:** the hook never changes the exit of the program it watches.

## Motivation

The hook makes `openat`, `write`, `writev`, `rt_sigprocmask` and `close` in the program it watches, and a seccomp filter that kills on
one the program itself never makes ends it with 159. Seen: `write` in a musl program, whose `printf` uses `writev`; `fallocate` in the
constructor, under an inherited filter (round 271); `writev` with `--trace-opens`, at a full window or a contended open.

## Decision

```text
Route:     State them. `bga doctor` names the calls the hook makes in the program it watches, and which of them only with opens
           recorded; a guard derives the list from hook.c's own `SYS_` names and
           the libc names the built hook binds, so it cannot go stale. No call is replaced: which of
           `write` and `writev` a filter allows is not knowable from inside.
Rejected:  `writev` for START and END under musl: a glibc program's filter allows `write`, and one binary serves both (UX-2018)
Files:     tools/bga_doctor.py, tools/native_trace/hook.c, tests/unit/test_the_doctor_names_the_calls_the_hook_makes.py
Size:      ~30 lines, ~50 of tests
Guard:     tests/unit/test_the_doctor_names_the_calls_the_hook_makes.py
Mutation:  in the Outcome
Class:     product
Invariant: the hook never changes the exit of the program it watches, or the doctor names the call that may.
Proof:     "which calls?" - the source's own `SYS_` names.
Residual:  the step still ends; the reader learns why
Split:     with UX-3010
Question:  none
```

## Decomposition

surfaces: `write_log`, `allocate` in `tools/native_trace/hook.c`
inputs: a filter that kills, traps or refuses each call the hook makes
gap: an instrument ends the build it watches

## Attacks

With `UX-3010`'s pass: its 4 and 12.

## Required Fix

State which calls a traced program's filter must allow, or make none it does not.

## Out of Scope

A filter that kills on `openat`.

## Acceptance Test

The musl case keeps its exit, or `bga doctor` names the calls.

## Outcome (round 280, 2026-12-23) — 🟢 Done

**Premise:** held; the row asked for either half, and the hook cannot do its work without the calls, so they are said.

### The gap and the close, measured

`bga doctor` has a line `hook-calls` with the calls of any traced step and those `--trace-opens` adds; main has none. The guard
holds the list to the hook's `SYS_` names and to the libc names its library binds, and a step without opens lives under a filter
that kills on the second list.

### Mutations verified red and reverted

| mutation | reddened |
|---|---|
| the list forgets `getcwd`; a call moved to the wrong line | `test_every_raw_call_in_the_source_is_named` |
| the list forgets `kill` | the same |
| `newfstatat` under opens alone (Codex, on `ded82ce6d`: exit 159 at start under an inherited filter) | `test_a_step_that_records_no_opens_makes_none_of_the_others`, once its program starts under the filter |

**Deviation:** the musl case still ends with 159, as the Acceptance Test's second half allows.
