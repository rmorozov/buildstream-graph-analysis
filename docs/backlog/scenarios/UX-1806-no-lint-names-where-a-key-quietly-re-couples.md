# UX-1806: no lint names a shared include across layers, a cutter inside a waist, or an interface's runtime edge back to its implementation

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1800` | **Found by:** Ruslan's element-splitting thread, 2026-12-05 ([graph-narrowing.md](../../design/graph-narrowing.md); prototype in /mnt/project-files/element-splitting-2026-12-05/) | **Serves:** R3, R2 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

fdsdk re-couples in three measured shapes. `bootstrap/build/python3.bst`, `pkg-config` and `rsync` share includes with their runtime twins, and those 14, 13 and 7 changes were the widest cause of 31 world commits. The kernel's `include/linux.yml` also feeds bpftool, perf and the config utilities, so a kernel bump re-keys about 260 elements, not 49. `linux-headers` build-depends on rsync, which re-keyed it twice as often as its own ref. And by the trigger rule a build dependency's runtime closure is in the key, so an interface element with a runtime edge to its implementation re-couples every consumer.

## Decomposition

Surfaces: the project reader of `UX-1800`; `compute_rebuild_triggers`; the findings vocabulary and its published id list. Input classes: an include shared by elements in different trigger-set size classes; an element whose own ref moves rarely but whose build tools re-key it often (`linux-headers` through rsync); an interface-named element with a runtime edge to an element sharing its source; none of these.

## Required Fix

A project-only check (no capture) that names: includes shared across elements whose blasts differ by an order of magnitude; elements whose blast is mostly reached through their build tools; runtime edges from an element to another sharing its source url. Each finding names the edge or include and the blast it adds.

## Out of Scope

Suggesting the fix. The libc case (do the build tools run on the libc being split?) is read by hand from the staged tools' ELF interpreters: on fdsdk gcc, make and sh do, in every sandbox.

## Acceptance Test

On fdsdk at `cc867253` the check names `include/python3.yml`, the kernel include shared with bpftool, and `linux-headers -> rsync`. A fixture project carries each shape and a clean twin; a mutation that compares blasts by count rather than ratio reddens the twin.
