# UX-2216: the patched single pool is read against off and today's auto

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-2213 | **Found by:** Ruslan, 2026-12-15 (the BuildStream integration analysis) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:CodSpeed x64

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

The patch is an intervention; it earns a place beside `--jobserver auto` only with a reading. Today's numbers:
`11-serial-giant` auto −19% at bst defaults, `13-mixed-graph` auto at 32 builders 182 s against 143.6 s off at 8,
admission worse (202/217/203 s) (`docs/guides/jobserver.md`).

## Decomposition

surfaces: `examples/11-serial-giant`, `examples/13-mixed-graph`, the CodSpeed x64 workflow in bga-bench,
`docs/guides/jobserver.md`
guards: none new; the arms' notices carry wall, peak width and cores busy
gap: no reading of a single pool serving builders
track: after UX-2213 (and UX-2211); arms off, auto, patched, three interleaved repeats

## Required Fix

Three arms on both examples, three interleaved repeats, on CodSpeed x64: `off` at the guide's builders, `auto` at
the guide's builders, `patched` at builders = cores. Read peak width and cores busy first, wall second.

## Out of Scope

A default change; the 16-core owner host (`UX-1280`).

## Acceptance Test

The table of the three arms per example with run ids pasted into the Outcome (CodSpeed x64).
