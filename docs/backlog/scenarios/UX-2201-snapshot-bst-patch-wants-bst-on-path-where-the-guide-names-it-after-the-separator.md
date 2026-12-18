# UX-2201: `snapshot --bst-patch` wants `bst` on PATH where the guide names it after the separator

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** walk seed 11, finding 9 (2026-12-16) | **Serves:** R2 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write (`test_snapshot_takes_the_named_bst.py`)

## Motivation

`jobserver.md` says to name the venv's `bin/bst` after `--`. `bga snapshot --bst-patch jobserver --jobserver auto --
/venv/bin/bst build all.bst`, with that venv not on PATH, prints "Error: bst is not on PATH, so this build cannot
start", exit 2 (walk seed 11, `bb15f7c8`). `capture run` takes the named path.

## Decomposition

Input classes: the named `bst` on PATH; off PATH; a second `bst` earlier on PATH. Journey: `bga snapshot` with the
patch.

## Required Fix

`snapshot` resolves the `bst` named after `--`, as `capture run` does, or the guide says it needs `bst` on PATH.

## Out of Scope

`snapshot` without `--bst-patch`.

## Acceptance Test

`snapshot --bst-patch` with a venv `bst` off PATH starts that `bst`, or the guide's sentence says otherwise (container).

## Decision

```text
Route:     snapshot's `main` skips `why_the_build_cannot_start` when --bst-patch is set and command[0] names a path:
           the preflight below it resolves and judges that exact file, as `capture run` does; stock snapshot unchanged
Rejected:  `why_the_build_cannot_start` checking any slashed command by path - moves stock snapshot (Out of Scope)
           and UX-150's sibling remedy; a guide sentence requiring PATH - a limit `capture run` does not have
Files:     tools/bga_snapshot.py, tests/unit/test_snapshot_takes_the_named_bst.py
Size:      ~40 (4 code, 35 test)
Guard:     test_snapshot_takes_the_named_bst.py - PATH without the venv, and PATH with another bst first:
           `snapshot --bst-patch jobserver --jobserver auto -- VENV/bin/bst build t.bst` reaches
           `bst_patch_preflight` with VENV/bin/bst (stubbed to refuse: nothing runs) and stderr has no "not on PATH"
Mutation:  remove the skip -> exit 2 "bst is not on PATH" before the preflight
Class:     product
Invariant: none; Proof: none - not systems code
Split:     own track, parallel with track A and UX-2222; before UX-2223 (both write snapshot's `main`)
```
