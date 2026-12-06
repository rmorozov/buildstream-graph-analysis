# UX-1816: a non-strict review lane is not read against the strict merge lane on one commit, so neither its saving nor what it misses is known

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** Ruslan's element-splitting thread, 2026-12-05 ([graph-narrowing.md](../../design/graph-narrowing.md); prototype in /mnt/project-files/element-splitting-2026-12-05/) | **Serves:** R4, R3 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

Non-strict trusts every ABI forever; strict trusts nothing, so every tool bump re-keys the world. A non-strict review lane with `strict: true` on interface edges gives "rebuild when the interface moved", but `strict` is per direct edge and a stack's weak key is name-only: on fdsdk that is about 950 direct edges, or a core change. Non-strict artifacts are not release artifacts, so the merge lane stays strict. Build type is already an axis of the comparison class, so both lanes on one commit are two captures bga can compare.

## Decomposition

Surfaces: the capture's build-type record; `bga compare` across two build types of one commit; a per-element table of built in one lane only. Input classes: an element rebuilt in strict only; one reused in non-strict whose strict rebuild changed its output; one rebuilt in both; a stack between consumer and interface.

## Required Fix

For two captures of one commit, one strict and one non-strict, publish the elements built in the strict lane only, the seconds the non-strict lane saved, and among those the elements whose strict artifact differs from the one the non-strict lane reused (what it missed).

## Out of Scope

Making `strict` reach through a stack. Choosing which edges are strict.

## Acceptance Test

On `bst-examples` with a header change in a library under two consumers, one with a `strict: true` edge, the non-strict capture rebuilds that consumer only, and the comparison names the other as reused with a differing strict artifact. A mutation that counts every reuse as safe without comparing artifacts reddens the missed-element case.
