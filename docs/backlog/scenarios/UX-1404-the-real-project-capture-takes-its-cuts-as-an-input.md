# UX-1404: the real-project capture takes its cuts as an input, so a second target can be captured

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 3 on fdsdk, 2026-11-28 (Ruslan's thread) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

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

## Decision

```text
Route:     a `cuts` dispatch input, default "" meaning the eight; the eight live once in
           `env CUTS: ${{ github.event.inputs.cuts || '<eight>' }}` (a schedule supplies no inputs); "Compute the rebuild
           set" expands CUTS into --cut args plus --cut "$TARGET" and gets `shell: bash`
Finding:   the named error exists (bst_rebuild_set.py:132, test_rebuild_set.py:143) but the step runs `bash -e` without
           pipefail, so `| tee` exits 0 with an empty rebuild-set.txt; `shell: bash` (-eo pipefail) is the mechanism
Rejected:  the default holding the eight (a second copy); a committed cuts file + flag; a Python pre-check step
Files:     .github/workflows/real-project-capture.yml (~+6/-8), tests/unit/test_the_capture_takes_its_cuts_as_an_input.py
Guard:     that file - `cuts` is a dispatch input; no literal `--cut components/` in the step; the step's shell is bash;
           inputs 8->9 (limit 10); no blank line in the description (test_the_capture_doc_reads_its_workflow.py:67)
Mutation:  remove `shell: bash`; re-hardcode one cut; delete the input - each reddens
Identity:  old and new expansions through tools.bst_rebuild_set on cap783 graph-declared.json, equal sha256 in the Outcome
Class:     product
Split:     one track
Question:  none; if a push is refused for workflow permission, the patch goes to Ruslan and the row stays open
```

## Outcome
