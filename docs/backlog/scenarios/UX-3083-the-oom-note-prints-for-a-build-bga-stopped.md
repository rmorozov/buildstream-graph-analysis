# UX-3083: the note on an OOM kill prints for a build bga stopped itself

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 277's breaker, second sighting of its file and class (`UX-2414`), 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/bst_native_build_tracer.py` · unrun-mode

**Guard:** `tests/unit/test_the_oom_note_needs_a_signal_9.py`

## Motivation

A script deaf to INT, TERM and HUP, its recording shim killed, `--trace-spine=auto` with a bazel element (484 and 485 joined, 4 of 4):

```text
  killed signal:15      5
  NOTE: a process the kernel killed with signal:9, with no cancellation around it, is the shape an OOM kill leaves. ...
```

No process ended by signal:9; the five were ended by bga's own SIGTERM. The note prints for any killed process, whatever the signal.

## Decomposition

surfaces: the outcomes block in `tools/bst_native_build_tracer.py`
input classes: killed by 9 only, by 15 only, by both, by none
guards: the printed block for each

## Decision

`Route:` the note is printed when the block counted a signal:9 among the outcomes it lists.
`Files:` `tools/bst_native_build_tracer.py`
`Guard:` `tests/unit/test_the_oom_note_needs_a_signal_9.py`
`Mutation:` drop the condition; ask for any killed process
`Class:` product
`Invariant:` the report names an OOM kill's shape only beside a process that signal 9 ended
`Proof:` the printed block for 9, for 15, for both and for none

## Attacks

- None on the condition. The JSON report's note words 9 and 15 apart already.

## Required Fix

The note prints only when a process ended by signal:9.

## Out of Scope

Telling a SIGKILL of bga's own stop from the kernel's.

## Acceptance Test

Records with signal:15 alone print no note; with one signal:9 they do. Dropping the condition reddens the first.

## Outcome (round 299, 2026-12-24) — 🟢 Done

**Premise:** held.

### The gap, measured

```text
a report whose processes ended by signal 15 or 19      "... an OOM kill leaves"
the guard on 5c050cb6e                                 2 failed, 3 passed
```

### After

```text
the guard here                                         5 passed
the note                                               only where `killed_by_signal` holds a 9
```

### Mutations verified red and reverted (2)

| # | mutation | failed |
|---|---|---|
| M1 | no condition | 3 |
| M2 | any killed process | 2 |

### Deviation from the Required Fix

None.
