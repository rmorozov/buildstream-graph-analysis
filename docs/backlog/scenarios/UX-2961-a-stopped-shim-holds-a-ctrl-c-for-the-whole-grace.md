# UX-2961: a stopped shim holds a Ctrl-C for the whole grace

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 269's second breaker pass, 2026-12-23, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/bst_run_wrapped.py` · signal

**Guard:** `tests/unit/test_a_build_run_through_a_wrapper_script_is_captured.py`

## Motivation

`bga capture run -- s.sh`, the shim that records its `bst` stopped by a SIGSTOP, one Ctrl-C: `bst` is told nothing, since its shim is
to pass the signal on, and is killed when the grace is over: 36.2 s at a grace of 6 s, 330 s by default. `UX-2801` answers it for a
stopped inner capture. With that capture in the script's background main told `bst` at once, and now it is told at the grace's end.

## Decomposition

surfaces: `_Stop.tell`, `_Stop.running` in `tools/bst_run_wrapped.py`; `answers` in `tools/process_tree.py`
inputs: the shim of a capture, of an inner one, and of the one around it, stopped before and during the stop
gap: `shims` in `tell` asks for a handler, not for a process that runs

## Decision

```text
Route:     Each stage of a stop continues (SIGCONT) a shim of ours it finds stopped, once. The shim then passes the signal on
           and reads its `bst` to the end.
Rejected:  The Required Fix's words, `bst` told directly and the shim not waited for: BuildStream 2.8.2 hangs on a SIGINT when nobody
           reads its output (`UX-2683`), and a script that waits for the shim never ends.
Files:     tools/bst_run_wrapped.py tools/process_tree.py
Size:      10
Guard:     test_a_build_run_through_a_wrapper_script_is_captured.py
Mutation:  no SIGCONT
Class:     product (R4)
Invariant: `UX-2963`'s.
Proof:     "is it stopped": the kernel's state letter. "is it our shim": it is in the capture's records and runs the shim's file.
```

## Required Fix

The `bst` of a stopped shim is told directly, and the stop does not wait for that shim.

## Out of Scope

A stopped `bst`.

## Acceptance Test

A stopped shim and one Ctrl-C: the fake `bst` ends as stopped within 10 s. A mutation that tells the shim alone reddens it (container).

## Outcome (round 285, 2026-12-24) — 🟢 Done

**Premise:** held.

### The gap and the close, measured

Real BuildStream 2.8.2, 4 CPUs, three elements building; one SIGINT to the capture, its shim stopped by SIGSTOP, a grace of 6 s:

```text
main   36.2 and 36.5 s
here   0.5 and 0.9 s, with `bst`'s summary in the log
```

### Mutations verified red and reverted

| mutation | reddened |
|---|---|
| no SIGCONT | `test_a_stopped_shim_is_continued_by_a_stop` |
| one that moves again in the kill step not stopped again | `test_one_continued_while_the_others_freeze_is_stopped_again` |

**Deviation:** the shim is continued, not passed over: BuildStream hangs on a SIGINT when nobody reads its output (`UX-2683`).
