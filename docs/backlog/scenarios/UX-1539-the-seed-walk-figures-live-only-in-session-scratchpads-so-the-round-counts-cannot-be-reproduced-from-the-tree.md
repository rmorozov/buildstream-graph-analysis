# UX-1539: the seed-walk figures live only in session scratchpads, so the round's seed counts cannot be reproduced from the tree

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the round-182 close, checking the seed figures against the tree | **Serves:** — | **Topic:** guards | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** none — open; the tool's own test lands with the tool

## Motivation

The round's "0 of 3000 seeds" figures come from `walkrange.py` over seeds 0-2999 (the 300-step walk). That script lives in session scratchpads. A later round cannot rerun it from the tree, so the figure cannot be reproduced.

Class: process.

## Decision

- **Route:** a tracked tool, `tools/dev_seed_walk.py`, that runs the 300-step walk over a seed range and asserts the judged invariant per seed.
- **Exclusion:** the known ENOSPC-refused-final case is excluded by name and printed, never silently skipped.
- **Rejected:** keeping the script in scratchpads (not reproducible); counting the exclusion silently (hides the judgement).

## Decomposition

surfaces: `tools/dev_seed_walk.py` (new); the walk it calls
guards: the tool's own run over a fixed range prints the red count and the excluded seeds
gap: the round's seed figures have no tracked source
track: bounded

## Required Fix

Add `tools/dev_seed_walk.py <lo> <hi>`: runs the walk per seed, asserts the judged invariant, prints the red seeds and the excluded ENOSPC seeds by name, and exits nonzero on any red seed outside the exclusion.

## Out of Scope

The walk's harness and the invariant's wording. Fixing the ENOSPC-refused-final case.

## Acceptance Test

`dev_seed_walk.py 0 2999` prints the red count and the excluded seeds for the round's 3000-seed range. Mutation: drop the exclusion list (the excluded seeds go red).

## Outcome
