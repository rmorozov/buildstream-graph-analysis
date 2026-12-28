# UX-1810: a component built twice, with tests on and off, is not paired, so its doubled cost is never shown

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** Ruslan's element-splitting thread, 2026-12-05 ([graph-narrowing.md](../../design/graph-narrowing.md); prototype in /mnt/project-files/element-splitting-2026-12-05/) | **Serves:** R3, R8 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Lows:** `report` · message

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

A tests-on and a tests-off element of one component share sources and compile the same files twice. The doubled time per rebuild is the price of keeping test dependencies out of the library's key, and the comparison against recc on both builds or a leaf check element needs it as a number. Matching compiler argv across the two bounds the recc hit rate; Plane 2 records opened paths, not content, so it bounds rather than confirms.

## Decomposition

Surfaces: the source inventory (`bga/sources.py`); snapshot durations; Plane 2 argv when present. Input classes: two elements with one source url and ref; one url, two refs; a name pattern match with no shared source; argv identical but for the build root.

## Required Fix

Pair elements that share a source url and ref **and** match a declared name pattern (`<name>` with `<name>-tests`, `-check` or `-notests`; monorepo siblings such as kernel, bpftool and perf share a source and are not pairs); per pair publish both durations, the duplicated seconds per rebuild (the smaller duration, an upper bound from Plane 1), and, with Plane 2, the share of compiler invocations whose argv match after the build root is normalised.

## Out of Scope

Merging the pair. Proving identical inputs.

## Acceptance Test

On a fixture with `lib.bst` and `lib-tests.bst` on one source, the pair is found and the duplicated seconds equal the smaller duration; an element sharing only the name pattern, and one sharing only the source, are not paired. A mutation dropping either condition reddens one of them.
