# UX-2201: `snapshot --bst-patch` wants `bst` on PATH where the guide names it after the separator

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** walk seed 11, finding 9 (2026-12-16) | **Serves:** R2 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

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
