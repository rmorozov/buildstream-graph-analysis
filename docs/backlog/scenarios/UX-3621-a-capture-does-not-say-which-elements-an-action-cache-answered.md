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
           The answer is the first line after the command's text, and the wrapper's own `ran` overrules one that a script printed.
Capture:   `run-context.json` gains `reused_commands: {elements: {uid: {answered, ran, answered_at}}, asked, logs_read, logs_unread}`, elements with
           an answer only, and nothing at all where no cache was asked. The log tree is the one BuildStream's heading names.
           `run_instance` carries it into the analysis when an element has one. A capture without the field says nothing, as before.
Tracer:    an answered block names no sandbox, so its command digest attributes none. `commands_not_observed` lists an element all of whose commands
           were answered under `reused_elements` and not as a gap.
Compare:   an element that ran nothing in one run only is set aside, and so is one that the candidate skipped more commands of and finished in under
           0.9 of its baseline time. One answered in part (its dependencies' integration commands) is else judged as it ran. Set aside: no delta, `not_comparable`, not in the machine's ratio, not
           among the changed elements. The total is read as if both runs had built them: the run that did is timed again, its recorded order and delays
           kept (`UX-3601`), with every other element at the other run's time and an element only one run built at none. Nothing long goes into a short schedule.
           The verdict, the band and the gate read that total; the measured one stays published beside it. Where nothing else moved: `different_work`.
Hidden:    what is left runs on an emptier machine. A movement under a fifth of the share set aside names no direction and fails no gate, and both say so.
Band:      a baseline run with an element that ran nothing is left out of the noise band, with the count.
Unread:    no replay (no tasks) leaves the read total unknown: the pair is `low-confidence` by `reused`, so no gate reads it, and it says so.
           A build log that could not be read in a run that asked a cache does the same, by `reused_logs`.
Efficiency: `--fail-on-efficiency-regression` is not applied to a pair with elements set aside; `--min-efficiency` reads the candidate as it was.
Files:     tools/reuse/log.py, tools/_run_context_common.py, tools/bst_extract_run.py, tools/bst_native_build_tracer.py, bga/analyzer.py, bga/ingest/,
           bga/reused.py, bga/compare.py, bga/report/, bga/schemas.py, bga/viewer/, tests/unit/test_reused_elements_are_not_a_speedup.py
Mutation:  the answered element's time counted; the set-aside row left in the machine's ratio; the answered block's digest kept; an unread log read as "none"
Class:     product
Invariant: with no element answered, every document and exit code is byte for byte what it was. A slowdown in an element that ran is judged as it would be had
           nothing been answered, and no element is called faster for a command that only the other run ran, beyond a tenth of its time
Proof:     every task's time is a measurement of one of the two runs, and the schedule is the recorded one; what that leaves out is bounded by `Hidden`,
           read on round 311's eight freedesktop-sdk pairs, in which no output moved
```

## Attacks

The breaker's pass on the built code (`m`: reproduced), each answered in the Decision above unless it says otherwise:

- High · identity - the integration command is answered and the build commands ran slower: the slowdown passes (m: 5 s to 15 s read as +1.6%)
- High · failed-write - the build logs are elsewhere (`bst -c`, `cachedir`, `logdir: ~/x`), deleted or renamed (m: `IMPROVED -80.1%`)
- High · scale - answered runs in the band's history, neither compared run answered (m: band -27 to 311 s, +50 s exits 0)
- High · identity - both runs answered the same number of commands, but not the same ones (m: 39 s to 4 s was `improved`)
- High · identity - answered count equal, one side also ran a command (m: 2 s to 39 s, exit 4)
- Medium · identity - a build script prints an answer (m). In a plain build a first output line that is one still counts: accepted, as both runs print it
- Medium · unrun-mode - the total slows through fewer builders or idle time while one element is answered (m: `different work`, gate exit 4). Now neither
  says it: time between elements is not in the read total, and the guide says so
- Medium · unrun-mode - the efficiency gates on a pair with answers (m: occupancy 98.8% to 32.4%, exit 5)
- Medium · ordering - a first try runs 100 s and fails, the retry is answered (m: 242 s read as 182 s)
- Low · failed-write - a malformed `reused_commands` (m: traceback, exit 2)
- Low · unrun-mode - the failing gate names the machine where answers moved the total (m)

## Out of Scope

The lookup itself (`UX-3620`).

## Acceptance Test

Two captures of the toy project, the second with two elements answered and one made slower: the gate reads the slower one as slower and names the two as answered.
A mutation that counts an answered element's time reddens it.
