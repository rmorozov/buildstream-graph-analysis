# UX-3621: a capture does not say which elements an action cache answered

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-3620`, `UX-3425` | **Found by:** round 311's design, 2026-12-25 ([early-cutoff.md](../../design/early-cutoff.md)) | **Serves:** R3, R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_reused_elements_are_not_a_speedup.py

## Motivation

An element whose sandbox command is answered from an action cache builds in about 3 s and starts no process. The tracer's report on the toy project, three elements
answered, reads as three elements with a gap in the trace:

```text
commands_not_observed.elements_with_gap   app.bst gen.bst top.bst
app.bst   named cat mkdir sleep   observed (none)
```

A comparison with an earlier build would count the skipped work as a speedup, and in the gate that can cover a real slowdown elsewhere. BuildStream's own
remote execution answers the same way and logs `Action result found in action cache`, so this is not only about `UX-3620`.

## Decomposition

surfaces: the capture's run context; the tracer's `commands_not_observed`; `bga compare` and its gate; the report and the page's element table
inputs: every command answered; one of two answered; none; BuildStream's own message; a capture from before this row
journey: R3 gates a review build in which half the elements were answered
gap: nothing records that a command was answered

## Required Fix

The capture records, per element, commands answered and commands run. The report names answered elements instead of listing a gap. A comparison sets an element
answered on one side aside from the time judgement and says how many and how much, as it does for elements only one build has.

## Decision

```text
Source:    the build log of each element that Plane 1's BUILD START line names. `bga-reuse: answered DIGEST` and BuildStream's own
           `Action result found in action cache` are an answer; a `Running commands` block with neither is a command that ran.
Capture:   `run-context.json` gains `reused_commands: {elements: {uid: {answered, ran}}, logs_read, logs_unread}`, elements with an answer only.
           `run_instance` carries it into the analysis when an element has one. A capture without the field says nothing, as before.
Tracer:    an answered block names no sandbox, so its command digest attributes none. `commands_not_observed` lists an element all of whose commands
           were answered under `reused_elements` and not as a gap.
Compare:   an element whose number of answered commands differs between the runs is set aside: no delta, `not_comparable`, not in the machine's ratio, not
           among the changed elements. The candidate's length is then read as if those elements had taken their baseline time at the machine's
           ratio: a replay of the candidate's own tasks with and without, the difference put on the measured total. The verdict, the band and the gate read that
           total; the measured one stays published beside it. Where nothing else moved, the verdict is `different_work`.
Unread:    no replay (no tasks) leaves the read total unknown: the pair is `low-confidence` by `reused`, so no gate reads it, and it says so.
Files:     tools/reuse/log.py, tools/_run_context_common.py, tools/bst_extract_run.py, tools/bst_native_build_tracer.py, bga/analyzer.py, bga/ingest/,
           bga/reused.py, bga/compare.py, bga/report/, bga/schemas.py, bga/viewer/, tests/unit/test_reused_elements_are_not_a_speedup.py
Mutation:  the answered element's time counted; the set-aside row left in the machine's ratio; the answered block's digest kept; an unread log read as "none"
Class:     product
Invariant: with no element answered, every document and exit code is byte for byte what it was. A slowdown in an element that ran is judged as it would be had
           nothing been answered, and no answered element is ever called faster
Proof:     the put-back time is the baseline's own measurement of the same element, placed by the same replay that `UX-3601` reads the changed elements with
```

## Out of Scope

The lookup itself (`UX-3620`).

## Acceptance Test

Two captures of the toy project, the second with two elements answered and one made slower: the gate reads the slower one as slower and names the two as answered.
A mutation that counts an answered element's time reddens it.
