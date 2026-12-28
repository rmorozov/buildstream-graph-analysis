# UX-2631: what the FUSE file view costs against `copy-or-link` staging is unread on a real build

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-2440 | **Found by:** UX-2440's design readings (R6), 2026-12-22 | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`buildbox-casd` can stage a sandbox without `buildbox-fuse` (`BUILDBOX_STAGER=copy-or-link`, or its
`--staging-mode`). On UX-2440's toy, four storms of 60,000 one-line writes took 7.94 and 8.11 s of wall through FUSE
and 1.16 and 1.09 s without it (2 builders, this container). That toy stages a few dozen files; staging a full
sysroot by copy or link may cost more than the view saves, and nobody has read it.

A second case, on the owner's 16-core Ryzen 5950X: the giant example's generator, 2.5 million lines at one write each,
took 13.1 s at 98% of a core outside the sandbox and about 54 s at 0.42 of a core inside, with 5.2 million voluntary
switches, two per line. No daemon was read there, so laying it on `buildbox-fuse` is inferred from UX-2440's toy.
`UX-2501` has since made that generator write in blocks: this case needs the generator from before it.

## Decomposition

surfaces: a reading on `examples/13-mixed-graph`, `docs/guides/`; no product code until the reading says so
inputs: a write-heavy element, a compile-heavy element, a large staged root, a cache on another filesystem (copy,
not link)
gap: a possible large lever with one toy reading behind it

## Required Fix

Read wall and host CPU for both stagers on `examples/13-mixed-graph`, cold, and say what `copy-or-link` gives up
(disk, staging time, protection of the shared cache). Then write it in the guide, or close this with the numbers.

## Out of Scope

Changing BuildStream's default; bga setting the variable itself.

## Acceptance Test

Both arms' wall, host CPU and staging time are pasted from the container, with the one-line verdict.
