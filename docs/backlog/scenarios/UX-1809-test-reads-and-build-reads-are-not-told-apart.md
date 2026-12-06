# UX-1809: an element's reads under its test runner are not told apart from its build's, so test-only dependencies stay in the key

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** Ruslan's element-splitting thread, 2026-12-05 ([graph-narrowing.md](../../design/graph-narrowing.md); prototype in /mnt/project-files/element-splitting-2026-12-05/) | **Serves:** R2, R3 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

Components are built twice, tests on and off, because tests need more dependencies than the library. Moving tests to a leaf check element is right only for dependencies the build itself never reads. Plane 2 ties every process to its element and records argv, so processes under `make check`, `ctest`, `meson test` or `pytest`, and compiler processes whose input is a test source, can be separated from the build's.

## Decomposition

Surfaces: the Plane 2 process tree; `UX-1802`'s per-dependency opens; a per-element test-phase split. Input classes: a test runner as an ancestor; a test source compiled by the main build; a dependency read by both phases; no tests run.

## Required Fix

Per (element, dependency), opens split into build phase and test phase, and the dependencies read only in the test phase named as candidates to move to a leaf.

## Out of Scope

Classifying test sources for every build system. Writing the leaf elements.

## Acceptance Test

On a `bst-examples` element whose `make check` reads a dependency the build does not, that dependency reads test-only; a dependency used by both reads both. A mutation that ignores ancestors and reads argv alone reddens the nested case.
