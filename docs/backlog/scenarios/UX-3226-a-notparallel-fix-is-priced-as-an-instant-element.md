# UX-3226: a `notparallel` fix is priced as if the element became instant

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** the agent-skills outsider walk, 2026-12-24, main afdd942fc, examples/06 (/mnt/project-files/agent-skills-walk-2026-12-24/) | **Serves:** R1, R2 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`correlate` says core `asked for -j1: remove notparallel` and that fixing it `saves 7.0 s (23.0% of the build)`. The
7.0 s is the element becoming instant; no estimate is given at the host's width. Measured after the fix, core went from
10 s to 4 s (stall, step 9).

## Decomposition

surfaces: the element saving in `bga/whatif` and the correlate line for a `-j1` element
inputs: a `-j1` element on 4 cores, on 1 core; an element already wide
journey: R1 decides whether the parallelism fix is worth it
gap: the price is an upper bound labelled as a saving

## Required Fix

For an element whose native build asked for -j1, the saving is projected at the host's cores from its measured CPU (or labelled as the upper bound).

## Out of Scope

A model of the element's own serial fraction.

## Acceptance Test

On the macro_micro fixture, core's priced saving is below 7.0 s and the text says what it assumes; restoring the instant price reddens it.
