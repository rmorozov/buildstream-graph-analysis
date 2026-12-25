# UX-3621: a capture does not say which elements an action cache answered

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 311's design, 2026-12-25 ([early-cutoff.md](../../design/early-cutoff.md)) | **Serves:** R3, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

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

## Out of Scope

The lookup itself (`UX-3620`).

## Acceptance Test

Two captures of the toy project, the second with two elements answered and one made slower: the gate reads the slower one as slower and names the two as answered.
A mutation that counts an answered element's time reddens it.
