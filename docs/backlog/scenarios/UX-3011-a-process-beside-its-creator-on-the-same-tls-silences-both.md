# UX-3011: a process that runs beside its creator on the same TLS silences both

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 274's breaker, 2026-12-23, pre-existing | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_an_open_is_recorded_whoever_is_in_the_hook.py`

**Invariant:** a path the program opened is in the log, or the log says a block or a path was lost.

## Motivation

A raw `clone(CLONE_VM | SIGCHLD)` from the main thread shares its thread-local storage, so `g_in_hook` too: whoever opens while the
other is in the hook is skipped. Both sides opening files, 5 runs of 4,000 opens: 3,372 of 20,000 paths gone, 9,531 before `UX-3003`, unsaid.
With TLS of its own (`CLONE_SETTLS`) such a child loses none.

## Decision

```text
Route:     `UX-3010`'s 1 and 2: no flag and no cached cwd on the shared storage. The window's lock already serializes the two.
Files:     tools/native_trace/hook.c, tests/unit/test_an_open_is_recorded_whoever_is_in_the_hook.py
Size:      in UX-3010
Guard:     tests/unit/test_an_open_is_recorded_whoever_is_in_the_hook.py - both sides opening absolute paths, and relative ones from
           two directories; `UX-1786`'s child killed in the hook, then an open of its creator's
Mutation:  in the Outcome
Class:     product
Invariant: a path the program opened is in the log, or the log says a block or a path was lost.
Proof:     "is somebody else in the hook?" - not asked any more. "whose directory?" - the kernel's answer to the caller.
Residual:  `errno` and stdio on a shared storage are the program's own problem.
Split:     with UX-3010
Question:  none
```

## Decomposition

surfaces: `open`, `openat` in `tools/native_trace/hook.c`
inputs: a CLONE_VM child without CLONE_SETTLS, beside its creator
gap: a path is lost and nothing says so

## Attacks

With `UX-3010`'s pass, which found nothing in the dropped `chdir` and `fchdir` wrappers: a CLONE_FS sharer and a raw `chdir` are now right.

## Required Fix

Both sides are recorded, or the log counts what was skipped.

## Out of Scope

A vfork child: its creator is stopped.

## Acceptance Test

The clone case loses no path that the log does not count.

## Outcome (round 280, 2026-12-23) — 🟢 Done

**Premise:** held; and the sharer's directory was joined to its creator's relative paths, which the row did not know.

### The gap and the close, measured

```text
5 runs of 2 x 2,000 opens, one storage          main                               here
absolute                                        1,031 of 20,000 lost               0
relative, from two directories                  11,736 lost, 8,714 nobody opened   0, 0
100 sharers killed in the hook, then an open    logged in 63 of 100 runs           100 of 100 (`UX-1786`)
```

### Mutations verified red and reverted

| mutation | reddened |
|---|---|
| the flag back | `test_two_processes_on_one_storage_are_both_recorded` |
| the cwd cached | the same, `[relative]` |

**Deviation:** `chdir` and `fchdir` are interposed no more: the kernel is asked at each relative open.
