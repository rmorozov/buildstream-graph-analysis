# UX-4526: no real build says what the pool saves on 16 real cores

**Priority:** Medium | **Status:** 🟡 In Progress | **Depends on:** — | **Found by:** `UX-4524`, round 370 | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:an x86 16-core host

**Guard:** none — a reading; the `local` job of `builders-pair.yml` runs its script

## Motivation

On real freedesktop-sdk changes the pool saved nothing on 4 CPUs (`UX-4520`) and up to 6% on 8 (`UX-4524`). On 16 cores only made-up projects were read (`UX-1280`). The one host at hand with 16 real cores is the owner's.

## Decomposition

surfaces: `docs/audits/data/round-364/local.sh`, `arms.py`, `series.json`; `.github/workflows/builders-pair.yml`
inputs: one thread of each core; every thread; a run stopped in the middle; a home with BuildStream's own cache in it
track: bounded: the harness exists, the arms are new

## Required Fix

- One command that builds each change seven ways on the reader's machine, all inside one folder: `4x8`, `4x8+pool`, `8x8`, `8x8+pool`, `4x16`, `4x16+pool`, `4x8`.
- By default it uses one thread of each real core; `CPUS=all` uses every thread.
- After a stop the same command goes on at the build it had begun.

## Out of Scope

A default changed from the result; `UX-1280`'s made-up projects.

## Acceptance Test

The `local` job is green: `local.sh` is stopped by a Ctrl-C in its second build, goes on, prints the table, and leaves no BuildStream folder in the home. Then the owner's reading is in a round document.
