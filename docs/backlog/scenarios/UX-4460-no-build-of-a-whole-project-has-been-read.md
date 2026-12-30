# UX-4460: no build above 131 elements has been read, and most element kinds of a real project never were

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the owner's ask of 2026-12-30 for wider freedesktop-sdk tests | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — a reading, not code

## Motivation

`components.bst` of freedesktop-sdk holds 848 elements. The captures and rehearsals up to round 352 built 348 of them, 131 at most in one build, and one target's closure over and over. Never built under `bga`: the kernel, Rust itself, Go programs, `grpc`, most of the Python packages, and 495 more. What is only known on small builds:

- whether each element's CPU, process list and log are right for the kinds not seen (`UX-4320` found 96% of a Go build missed, on a test program);
- whether the threaded `ld.lld` reading of `UX-4321` holds in a real BuildStream sandbox;
- what `bga` itself costs at the end of a build of five hours;
- whether the job pool gets through 383 real elements.

## Decomposition

surfaces: `docs/audits/data/round-360/`, `.github/workflows/whole-project.yml`
inputs: 783 elements above the toolchain, in five builds on GitHub's free runners; the largest again with `--jobserver auto`
track: judgement: which findings become tasks

## Required Fix

One commit of freedesktop-sdk, `fdsdk@133acabd`, each build stopped by SIGINT after 318 minutes of its job if it is not done:

| run | elements | what |
|---|---|---|
| `above-libxml2` | 383 | all that a change of `libxml2` rebuilds, the giants left out |
| `above-libxml2-pool` | 383 | the same under `--jobserver auto` |
| `the-rest` | 389 | every other element |
| `giants-llvm` | 3 | `llvm`, `cmake` twice |
| `giants-rust` | 2 | `rust`, `linux` |
| `giants-mixed` | 6 | `grpc` twice, `slang`, `gstreamer-plugins-rs`, `ovmf`, `gcc-base` |

The 65 elements of `bootstrap/` are left to the monthly cold capture, which builds them.

**Said before any build:**

1. `bga snapshot` leaves a report for all six, the ones stopped at their time included.
2. In `above-libxml2` and `the-rest` together, the capture misses under 5% of the kernel's CPU over all elements.
3. Every element that misses over 20% and 10 s of its CPU runs Go, or a linker that forks (`UX-4400`).
4. The time after the build is under 10% of the build in each run, and the peak memory under 4 GB.
5. The pool's build fails no element that the build without it finishes.

## Out of Scope

The review gate (`UX-4300`), and any repair: what is wrong is filed.

## Acceptance Test

`docs/audits/round-360.md` has every run, the five sentences answered right or wrong, the elements read badly with their cause, and a task for each defect.
