# UX-2276: the invariant checkers read every modelled capture

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-2275 | **Found by:** Ruslan, 2026-12-18 (the scenario lab, UX-2270's route) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

The owner's scenario lab (UX-2270) runs real bst, make, ninja and the LLVM and GCC tools with fake work at N
virtual cores, to find corner cases and per-tool costs across graph topologies, with no speed claims. This row is
the corner cases the owner asked the lab to find, as checker verdicts C1 to C6.

## Decomposition

surfaces: tools/vcpu/checks.py, tests/unit/test_every_modelled_capture_is_checked_for_six_invariants.py
guards: the one named below, plus the lane's shared walk guard
gap: the row does not exist
track: an implementer track on the model its block names, in a worktree

## Required Fix

Build the row the Decision below names, to its Guard and Mutation.

## Decision

The row as UX-2270's Decision v4.3 shapes it; "v4's", "v3.1's" and the lettered sections name parts of that
Decision, which is the full record:

```text
UX-2276    the invariant checkers read every modelled capture
Files:     tools/vcpu/checks.py, tests/unit/test_every_modelled_capture_is_checked_for_six_invariants.py
Size:      ~600 (checks ~340, guard ~260)
Route:     (b) above: C1 and C3 from raw rows, the product's verdicts beside, judged under fixed from the bind ledger and close vault with `no controller` beside (v4.3); C2
           pool-wide; C4 Graham's deadline plus measured per-element overhead on CP; C5a over three affinity
           points, one c-form across all; C5b suspects; C6 reaps; each verdict with its k-of-k bound; "what C5
           cannot see" written beside every C5 verdict.
Guard:     v4.1's fixtures with C5 split: C5a flags a tool reading 8, 4, 6 and passes one reading 8, 4, 8;
           C5b lists a tool with 4 threads at N 13 on 4 online CPUs and not one whose 8 equals max-jobs 8; a
           fixed-arm capture with one unreleased acquire reads C3 fail, `no controller` beside; a 64-deep chain of 0.1 s units passes C4 with
           its overhead term; k 3 prints 63%.
Mutation:  read C1 and C3 `not applicable` under fixed (the leak case: reds); also flag on two of three points (8, 4, 8 flags: reds), C5b
           without the explained-bound exclusion (max-jobs 8 is suspect: reds)
Class:     product
Invariant: none (reads files)
Proof:     v4.1's
Model:     sonnet high (dev_track_model.py: a written Decision)
```

## Out of Scope

Speed claims and calibration to a real host (the owner's re-scope, UX-2270); contention, which fake work cannot model.

## Acceptance Test

The guard in the block above passes, and its named mutation reddens it (the `falsify` skill).
