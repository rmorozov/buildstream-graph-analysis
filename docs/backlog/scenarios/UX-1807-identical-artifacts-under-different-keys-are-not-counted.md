# UX-1807: no reading counts rebuilds whose artifact came out identical under a new key, so early cutoff has no price

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** Ruslan's element-splitting thread, 2026-12-05 ([graph-narrowing.md](../../design/graph-narrowing.md); prototype in /mnt/project-files/element-splitting-2026-12-05/) | **Serves:** R3, R5 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

BuildStream's strict key hashes the dependencies' keys, never their output, so a rebuild with byte-identical output still re-keys everything above it. On fdsdk's year an ideal cutoff one level below every change removes 59.7% of re-keyed builds; on build tools alone 26.9%, on interfaces alone 0.8%. Whether real artifacts come out identical is what decides between a snapshot import, hash equivalence, or nothing. `bga/artifact_weight.py` (`UX-907`) already walks an artifact's CAS tree.

## Decomposition

Surfaces: `bga/artifact_weight.py`'s CAS reader; two caches or two captures of the same project; a published per-element cutoff table. Input classes: same element, different keys, identical `files` digest; identical files with different metadata; different files; an element present in one cache only.

## Required Fix

For two artifact caches publish per element whose key differs: whether the `files` tree digest is identical, and the build seconds above it that an identical one would have saved, by the trigger rule.

## Out of Scope

Making builds reproducible. Implementing cutoff in BuildStream.

## Acceptance Test

On two `bst-examples` builds differing by a same-line comment edit (no line shifts, built without `-g`) in a leaf's dependency, that dependency reads identical-under-new-key and its consumers' seconds are counted; a real code change reads different. A mutation comparing the artifact proto rather than the files tree reddens it.
