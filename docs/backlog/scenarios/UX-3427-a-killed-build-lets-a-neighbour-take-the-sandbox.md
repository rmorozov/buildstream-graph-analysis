# UX-3427: in a build that was killed, a neighbour with the same commands takes the sandbox

**Priority:** Medium | **Status:** 🟢 Done | **Found by:** the breaker on UX-3426, 2026-12-24 | **Serves:** R1, R2 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_killed_builds_sandbox_is_not_its_neighbours.py`

## Motivation

`build_spans_from_wrapped_log` drops an element with no end line, so `correlate_invocations` never sees it as a holder.
`a.bst` and `b.bst` both run `make -j1`; `a.bst` starts at 1.4 and never ends, `b.bst` is logged 2.4 to 5.4, and a's sandbox runs
0.95 to 4.45: it resolves to `b.bst`, where the rule says ambiguous. With an allowance of 1.0 s (before UX-3426) this input was
ambiguous, and one where b starts 0.9 s after the sandbox was wrong as well.

## Decomposition

surfaces: `build_spans_from_wrapped_log`, `correlate_invocations`, `_could_be` in `tools/bst_native_build_tracer.py`
inputs: `bst` killed; a nested step closed and the element not; every element ended
journey: a capture stopped by Ctrl-C or the OOM killer is reported all the same
gap: every guard's elements have an end line

## Decision

`Route:` `build_spans_from_wrapped_log` follows each element's BUILD lines: it ends with the step that began it, which names its log, or with a line that
names no open step (a failure's text). One that never ends gets `end = inf`. An open element's log is as good as a finished one's for the sandboxes that
began: `bst` writes and flushes a `Running commands` block before the sandbox starts. So an open element whose logs are read and do not end inside a block
is `settled` too, and holds only sandboxes of its own commands; without this, 110 to 231 right names per capture would be lost on the reading below.
`Files:` `tools/bst_native_build_tracer.py`
`Guard:` `tests/unit/test_a_killed_builds_sandbox_is_not_its_neighbours.py`
`Mutation:` drop the open element; end it at its last closed step; read a log cut inside a block as settled; drop `with_open`
`Class:` product
`Invariant:` a sandbox is named after an element only when every other element that was building beside it is known not to have run its commands
`Proof:` 36 real captures' finished builds give the same spans; three real captures stopped at 59 instants each name no sandbox wrongly.
The names they keep are an upper bound: a kill inside a block's own lines, which the cut captures do not have, makes that element's sandbox ambiguous

## Attacks

- High: an exception in a plugin ends an element with `BUG`, which no reader takes for an end, and the element would hold every later sandbox. Taken: it
  ends there, also inside a step. A stopped job's `INFO Job terminated` is followed by no sandbox of another element, so it needs no reader.
- Medium: `bst` prints a failed element's log, indented, and its lines may name another element as building. Taken: an indented line opens nothing.
- Medium: a silenced step prints its FAILURE alone, and two steps can share a name. Taken: both are guarded, and a retry's
  log line starts the steps again.
- Low: a log's name cut in half in the START line left an element settled with no log read, and a printed log's `BUG` line ended a neighbour. Taken:
  both.
- Low: `bst` is killed before it prints a START line; the sandbox's element is in no span and a neighbour with the same commands takes it. Not taken: it
  needs the kill within one tick of the start and equal commands. It stands under round 310's Breaker Lows.

## Required Fix

An element that started and never ended holds every sandbox after its start.

## Out of Scope

The allowances themselves (UX-3426).

## Acceptance Test

The input above is ambiguous; dropping the open element from the holders reddens it.

## Outcome

Closed in round 310, 2026-12-25. Reading: `docs/audits/data/round-310/who_owns_it.py CAPTURE...` over real captures with every sandbox named, cut at 59
instants each, the shims' digests kept, main then this row:

```text
783dba2b-cold          named 3578 -> 3692 of 3692, wrongly 0 -> 0
615ab47f-cold          named 3606 -> 3710 of 3710, wrongly 0 -> 0
54c4b504-incremental   named  990 -> 1113 of 1113, wrongly 0 -> 0
```

The finished builds in 36 real logs give the same 1553 spans on both. The input above is ambiguous.

17 mutations of the span and log rules, each red, over a baseline that is green: the open element dropped; any closing line ends the build; a failure's text
ends nothing; a new try keeps the last one's steps; a step named like a log is a try; a log cut inside its block, lost, or never read is settled; no open log
is; the caller does not ask; the start of its last step only; ended elements settled; a crash ends nothing, or keeps the last closed step's end, or counts in
a printed log; an indented line is the build's own; the first of two like steps.

Deviation: "holds every sandbox after its start" alone lost 6 to 23% of right names, so an open element whose log was read is asked for its commands.
Lows left are in the round document.
