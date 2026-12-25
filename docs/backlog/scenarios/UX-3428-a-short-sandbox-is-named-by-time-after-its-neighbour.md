# UX-3428: a short sandbox that ends before its START line is printed is named after a neighbour, by timing

**Priority:** Medium | **Status:** 🟢 Done | **Found by:** the breaker on UX-3426, 2026-12-24 | **Serves:** R1, R2 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_killed_builds_sandbox_is_not_its_neighbours.py`

## Motivation

With no commands digest, `correlate_invocations` asks for `span.start <= finished`, with no allowance for `bst`'s one-second
tick. `long.bst` is logged 0.4 to 60.4, `short.bst` at 11.4, and the sandbox runs 10.2 to 10.5: it resolves to `long.bst`. In the
breaker's simulated schedules without digests, 361 of 2,329 names were wrong.

## Decomposition

surfaces: the timing branch of `correlate_invocations` in `tools/bst_native_build_tracer.py`
inputs: a sandbox shorter than the tick; no digest; a digest that no log records beside an unsettled holder
journey: an old capture, or one whose argv the shim could not digest
gap: the timing guards start each sandbox after its START line

## Decision

`Route:` the timing branch takes an element too when the sandbox began within `START_LINE_TOLERANCE_S` before its START line, which is what the commands
branch asks. Testing the sandbox's end against the widened start instead would cost 9 of 13 names of a real capture; this costs 1 there.
`Files:` `tools/bst_native_build_tracer.py`
`Guard:` `tests/unit/test_a_killed_builds_sandbox_is_not_its_neighbours.py`
`Mutation:` no allowance; the allowance asked of the end
`Class:` product
`Invariant:` as `UX-3427`
`Proof:` a real capture with its digests taken away names 13 sandboxes, 1 wrongly, before, and 12, none wrongly, after

## Attacks

- Medium: a serial build of elements of one second each, without digests, fits two spans each; 20 names become 1. Accepted: what decides is the shim's
  digest, which each capture has carried since `UX-1399`, and the ten real captures with digests give the same report.

- Low: a real serial capture without digests, `783dba2b-incremental-b1j4`, names 16 of its 25 sandboxes, where timing named all 25. No digest says how
  many of those were right. Accepted for the same reason.

## Required Fix

The timing branch allows for the late START line as the commands branch does, so that the case is ambiguous.

## Out of Scope

Sandboxes with a digest (UX-3426).

## Acceptance Test

The input above is ambiguous; removing the allowance reddens it.

## Outcome

Closed in round 310, 2026-12-25. The same reading with every digest taken away, main then this row, over whole captures and over 59 cuts of each:

```text
                       whole: named, wrongly      cut: named, wrongly
783dba2b-cold          13, 1 -> 12, 0             372, 59 -> 318, 0
615ab47f-cold          13, 0 -> 13, 0             289, 0  -> 295, 0
54c4b504-incremental    8, 0 ->  8, 0             142, 0  -> 121, 0
```

The 59 are one wrong name at each cut of one build. Of 36 real captures the 10 with digests give the same report; by time, 19 of the others
name fewer sandboxes and one names one more.

3 mutations, each red: no allowance; the allowance asked of the end; the start alone.

Deviation: the allowance is asked of the sandbox's start, not of its end as the commands branch does, which would cost 9 of 13 names.
