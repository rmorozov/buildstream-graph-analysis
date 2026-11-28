# UX-1404: the real-project capture takes its cuts as an input, so a second target can be captured

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 3 on fdsdk, 2026-11-28 (Ruslan's thread) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

`.github/workflows/real-project-capture.yml` hardcodes eight `--cut` elements. A target whose closure lacks one (fdsdk
`components/llvm.bst`, which needs only runtime-minimal, cmake and python3-minimal) fails in `tools/bst_rebuild_set.py` with
`KeyError: cut elements not present in the graph`. A public LLVM case is the owner's wanted showcase.

## Decomposition

Surfaces: the workflow's inputs and "Compute the rebuild set" step. Classes: default (unchanged), a custom cut list, a cut absent from
the closure.

## Required Fix

A `cuts` dispatch input (space-separated, default the current eight); an absent cut is a named error before any build.

## Out of Scope

Choosing the LLVM cut; a per-runner host class pin.

## Acceptance Test

A dispatch with `target: components/llvm.bst` and `cuts: components/llvm.bst` reaches the build step (dispatched and read from a container through the jobs API); the scheduled run's
rebuild set is byte-identical to before.

## Outcome
