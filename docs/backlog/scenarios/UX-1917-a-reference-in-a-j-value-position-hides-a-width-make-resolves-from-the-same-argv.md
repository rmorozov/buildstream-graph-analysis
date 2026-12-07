# UX-1917: a reference in a -j value position hides a width make resolves from the same argv

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's breaker brk392h on #392 (c4005670, M2; /mnt/project-files/steward-breaker-2026-12-04/brk392h/REPORT.md) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

Under the two-expansion rule (`/mnt/project-files/wrappers-lane-206/classifier-from-392/classifier-c4005670-on-9ba153e7.patch`) a reference in a -j value position is unknown, so `MAKEFLAGS=-j $(N) N=8`,
`=-j8 --jobs=$(E)`, `=-j8 -j $(E)` and `=-j8 -j$(E)` write no row while make resets (72 of 72 runs; main names all 72,
three at the wrong width). The value is often in the same argv: a command-line variable overrides the makefile.

## Decomposition

surfaces: `jobs_word`, `_folds_width` (`pool_escapes.py`)
guards: `N=8` beside `-j $(N)`, an undefined reference, a makefile-only one, on 4.4.1 and 4.3
gap: a reference whose value the argv carries is not expanded
track: judgement — how far to expand from the argv

## Required Fix

A reference whose value the same argv defines is read expanded; one it does not stays unknown.

## Out of Scope

A width that needs make's version (`UX-1913`, `UX-1915`).

## Acceptance Test

brk392h's M2 cells: named at make's width wherever the argv defines the reference. Mutation: no expansion (red).
