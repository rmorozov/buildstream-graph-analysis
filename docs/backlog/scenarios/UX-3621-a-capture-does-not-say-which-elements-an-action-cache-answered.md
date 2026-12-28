# UX-3621: a capture does not say which elements an action cache answered

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-3620`, `UX-3425` | **Found by:** round 311's design, 2026-12-25 ([early-cutoff.md](../../design/early-cutoff.md)) | **Serves:** R3, R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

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
           0.9 of its baseline time. Set aside: no delta, `not_comparable`, not in the machine's ratio, not among the changed elements.
Range:     what the reusing run would have taken is not measured, so no figure stands for it. It is at least the measured total, and at most that and the
           other run's time for each element (the difference where it ran nothing, all of it where which commands were skipped is all that is known).
           The verdict is taken at both ends, the machine's ratio in it: `regressed` where the end with every saving against it is, `improved` where
           the end with every saving for it is, the common verdict where they agree, else `different_work`. The gate reads the first end, at its own
           limit, and where the other end would fail it says so.
Band:      baseline runs whose wholly answered elements are the baseline's own; the count of the others is said. None where the baseline saved time.
Unread:    a build log that could not be read in a run that asked a cache: `low-confidence` by `reused_logs`, and no gate reads the pair.
Efficiency: `--fail-on-efficiency-regression` is not applied to a pair with elements set aside; `--min-efficiency` reads the candidate as it was.
Files:     tools/reuse/log.py, tools/_run_context_common.py, tools/bst_extract_run.py, tools/bst_native_build_tracer.py, bga/analyzer.py, bga/ingest/,
           bga/reused.py, bga/compare.py, bga/report/, bga/schemas.py, bga/viewer/, tests/unit/test_reused_elements_are_not_a_speedup.py
Mutation:  the answered element's time counted; the set-aside row left in the machine's ratio; the answered block's digest kept; an unread log read as "none"
Class:     product
Invariant: with no element answered, every document and exit code is byte for byte what it was. No direction is named, and no gate fails, for what only
           an answer did; and a gate that passes a slowdown says that it could be one
Proof:     the least end is a measurement. The most is every skipped second put on the wall, more than any schedule of the same tasks at the same times needs
```

## Attacks

The breaker's pass on the built code (`m`: reproduced), each answered in the Decision above unless it says otherwise:

- High · identity - the integration command is answered and the build commands ran slower: the slowdown passes (m: 5 s to 15 s read as +1.6%)
- High · failed-write - the build logs are elsewhere (`bst -c`, `cachedir`, `logdir: ~/x`), deleted or renamed (m: `IMPROVED -80.1%`)
- High · scale - answered runs in the band's history, neither compared run answered (m: band -27 to 311 s, +50 s exits 0)
- High · identity - both runs answered the same number of commands, but not the same ones (m: 39 s to 4 s was `improved`)
- High · identity - answered count equal, one side also ran a command (m: 2 s to 39 s, exit 4)
- Medium · identity - a build script prints an answer (m). In a plain build a first output line that is one still counts: accepted, as both runs print it
- Medium · unrun-mode - the total slows through fewer builders or idle time while one element is answered (m: `different work`, gate exit 4)
- Medium · unrun-mode - the efficiency gates on a pair with answers (m: occupancy 98.8% to 32.4%, exit 5)
- Medium · ordering - a first try runs 100 s and fails, the retry is answered (m: 242 s read as 182 s)
- Low · failed-write - a malformed `reused_commands` (m: traceback, exit 2)
- Low · unrun-mode - the failing gate names the machine where answers moved the total (m)

The second pass, on what answered the first. Two designs that estimated the total (put back in the short run, then the long run timed again on its
recorded schedule) each named a wrong direction, and on round 311's eight freedesktop-sdk pairs the estimate never settled anything: replaced by `Range`.

- High · ordering - a slower element off the critical path, two answered: read +10.1%, exit 4, where the build was no longer (m; 8 of 320 random graphs)
- High · unrun-mode - a 200 s fetch, or one builder for two: 180 s to 342 s passes, "hides a change under about 4%" (m)
- High · identity - the baseline was answered and the band is of full builds: +73% read as inside the band (m)
- High · unrun-mode - two hosts: the bound was read with the machine's ratio taken out, the gate without (m: +15% passes)
- Medium · identity - an integration command answered hides, or makes, a slowdown in the element's own time (m: 40 s to 37 s; 10 s to 40 s)
- Medium · capacity - the bound printed on the real pairs was smaller than what passed (m: +11.5% under "about 9%")
- Medium · unrun-mode - "no other element moved" where 18 did (m)
- Low · identity - a malformed `answered_at` (m: traceback, exit 2)
- Medium · unrun-mode - on a faster machine the warning said "up to -44%" where the gate's own scale gives 11% (Codex)
- High · identity - baseline runs that reused a part of an element widened the band: 180 s to 230 s read as no change (Codex). A run is taken only
  where the same commands were answered
- High · unrun-mode - `--band-from-class` fell back to the 1% rule where reuse left it under three runs (Codex): it refuses, exit 8
- Medium · unrun-mode - `--fail-on-efficiency-regression` said "not applied" and failed all the same, exit 5; beside it the comment hid a failed
  `--min-efficiency` (Codex, and the check of its find)
- High · identity - elements reused in both runs were read as the machine's speed: lookups at twice the time hid a build at twice its time (Codex)
- Medium · unrun-mode - a baseline that reused what the candidate built dropped the band without a refusal, and "no baseline set supplied" (Codex)
- Medium · unrun-mode - the CI comment's gate row said "within" without what it cannot rule out (Codex)

After: 200 random graphs, reuse in either run, 98 real slowdowns: no wrong direction, 67 fail the gate, 31 pass with what cannot be ruled out, none silent.

With PR 540's gate, 1,800 random pairs whose changed elements came from the cache, on a machine that took 0.7 to 1.5 times as long, each read
beside the same pair built in full:

```text
                           pairs   gate fails, reused   gate fails, built in full
no effect (under 0.5%)       555            1                      7
faster by over 2%            393            0                      2
slower by over 2%            682          339                    673
```

What still fails wrongly is the order that several builders took, which a full build has too. Of the 341 slowdowns that only the full build failed, 2 passed
without the warning, both of 3%.

- Low · unrun-mode - the page opened "What changed since last time?" without a word on the total where no direction is named: it says why now, on round 315's
  meson pair "this run's 5.6 min would be up to 43.4 min"

## Out of Scope

The lookup itself (`UX-3620`).

## Acceptance Test

Two captures of the toy project, the second with two elements answered and one made slower: the gate names the two as answered, and
fails where the build is longer in spite of them; where it is not, the slower one is listed and the gate says what slowdown it cannot rule out.
A mutation that counts an answered element's time reddens it.

## Outcome

**The gap and the close.** The two updates of [`UX-3620`](UX-3620-a-rebuild-whose-inputs-came-out-identical-still-runs.md)'s Outcome, before and after, where no
output moved but the updated tool's:

```text
                                  main                          now
meson   1018 s to 338 s           IMPROVED                      DIFFERENT WORK: 42 elements reused, 338 s would be up to 2602 s
expat   1310 s to 959 s           IMPROVED                      DIFFERENT WORK: 33 elements reused, 959 s would be up to 2857 s
toy     180 s to 144 s, one element 40 s slower behind two answered
                                  IMPROVED, gate silent         DIFFERENT WORK, "cannot rule out a slowdown of up to 22%"
toy     180 s to 212 s, one answered, another 70 s slower
                                  regressed, exit 4             regressed, exit 4
```

A comparison without such elements is what it was: 34 pairs, four of them real, in every format and with both gates, against main `c6c5adabb`: 0 of 204 differ.

**Mutations**: 67, each red. Among them:

| mutation | red |
|---|---|
| the answered element's time counted; its row left in the machine's ratio | 17 failed, 6 failed |
| the saving not counted against a slowdown, or against a speedup | yes, each |
| the gate on the worst end; silent on what it cannot rule out; read without its own limit | yes, each |
| an unread log counted as read; positions not read; a nonsense record read | yes, each |
| the noise band takes runs that reused other elements, or other commands of one | yes, each |

**Deviation from the Required Fix:** the total is not read as if both runs had built the elements. Two estimates of it were built and dropped (`## Attacks`): the
most that can be said is a range, so a gate on a build that reuses much judges little and says so. On a build with a few answered elements it still judges.
