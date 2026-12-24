# UX-3021: an all-cached `bst` that a script runs by its path leaves no report

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 272's breaker, second sighting of its file and class (`UX-2414`), 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/bst_native_build_tracer.py` · unrun-mode

**Guard:** `tests/unit/test_a_capture_reports_its_own_build.py`

## Motivation

`bga capture run --wrapped-log log -- ./script.sh`, where the shim's log is refused at its first line and the script then runs
`../bin/bst build core.bst` by its path, everything cached: "bga saw no build start", exit 1, no report and no samples. Main wrote a report
of 0 processes. With no refusal both exit 2, "without running `bst build`". Round 260's line under the same path and class is another defect.

## Decomposition

surfaces: `run_traced_build`'s refused path in `tools/bst_native_build_tracer.py`
inputs: a refused shim log and a by-path `bst`, all cached; the same with a sandbox; a capture with no refusal
gap: a `bst` no shim saw is known by its sandboxes alone

## Decision

`Route:` a script that ended by itself after its log was refused is a build that ended: the teardown copies the samples and the diagnostics out,
the refused log is among the outputs named as failed, and the exit stays 1. The words: the script ran to its end, its log was refused, and bga saw
no `bst` start, so there is no report. No report of 0 processes: that is a claim that a build ran.
`Files:` `tools/bst_native_build_tracer.py`
`Guard:` `tests/unit/test_a_capture_reports_its_own_build.py`, a cell for the all-cached by-path `bst`
`Mutation:` leave the teardown to discard them
`Class:` product
`Invariant:` what was measured while a script ran to its end is kept, and no line claims a build bga did not see
`Proof:` the cell through `main` with the recording shim, a log refused at its first line and a by-path `bst` that starts no sandbox

## Attacks

- None.

## Required Fix

A script that ran to its end after a refused log keeps the samples and the diagnostics it has, and the words claim no more than bga saw.

## Out of Scope

A by-path `bst` whose sandbox left a trace, which is reported.

## Acceptance Test

A refused shim log and an all-cached by-path `bst`: the host samples are kept; a mutation that discards them reddens it (container).

## Outcome (round 299, 2026-12-24) — 🟢 Done

**Premise:** held.

### The gap, measured

```text
a script's build ends, its wrapped log is refused      the CPU samples discarded with it
the guard on 5c050cb6e                                 1 failed, 72 passed
```

### After

```text
the guard's file here                                  73 passed
the capture                                            keeps the samples and names the log it could not write
```

### Mutations verified red and reverted (2)

| # | mutation | failed |
|---|---|---|
| M1 | the samples discarded | 1 |
| M2 | the log not named | 1 |

### Deviation from the Required Fix

None.
