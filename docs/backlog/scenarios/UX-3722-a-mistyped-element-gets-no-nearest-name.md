# UX-3722: `whatif --element` and `blast` offer no nearest name for a mistyped element

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** walk seed 12, finding 2 and 3 (2026-12-25) | **Serves:** R1 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

`bga whatif RUN --element core.bts` prints "Not in this run's graph: core.bts" and no suggestion, where `--drop-edge lib-a.bst nope.bst` prints
"Nearest to nope.bst: core.bst, app.bst, codegen.bst". `bga blast core.bts` says "Resolved as a url" and "Check the spelling" (`0e8e0747d`).

## Decomposition

Input classes: a near miss; a name near nothing; a real url that no element uses. Journey: `bga blast NAME` by hand.

## Required Fix

Both name the nearest elements of the graph, as `--drop-edge` does. `blast` does not say it resolved a url where nothing was found.

## Out of Scope

Any other command's answers and exit codes.

## Acceptance Test

`core.bts` on `tests/fixtures/macro_micro/run` is answered with `core.bst` by both commands; exit `2` stays (container).
