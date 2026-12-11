# UX-1858: the gate's win, read as cores busy and peak

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-1856 | **Found by:** the below-make design, architect 2026-12-06 (`/mnt/project-files/below-make-enforcement/design.md` §6) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

Owner, 2026-12-11 (decision D3): the cgroup backstop stays report-only. Revisit with this row's numbers. The 16-core arm runs through `UX-2017`.

The gate is an intervention, so it has to show what it buys, read as peak and cores busy, never wall
(`docs/design/continuous-build-improvement.md`).

## Decomposition

surfaces: an example element, `examples/…/arms.sh`, the fdsdk census (`jobserver_escapes`)
guards: 4 and 16 cores, gate on and off, 3 repeats; the fdsdk field capture before and after
owner run: the 16-core arm lands as a `gate` mode of `graviton_arms.sh` (arms `off`, `on`); `tools/owner_reading.py` runs it once the usage line names it (`UX-2017`)
gap: no arm compares gate on against off
track: judgement

## Required Fix

An example element that forces `-j8` and carries the `UX-1846`/`UX-1848` spellings, plus `arms.sh` with the gate on and
off, on 4 and 16 cores. Then the fdsdk census of minted pools by class and their CPU, before and after.

## Out of Scope

The cgroup backstop (design §7, Ruslan's call).

## Acceptance Test

Gated: peak <= the pool, and on each of 3 repeats both `cpu_busy_cores` p95 and the `busy_over` row count are below
the ungated arm's. The residue in design §2 has a number, in CPU-seconds. Mutation: the gate left out of
`LD_PRELOAD` (the arm's peak reads 8).
