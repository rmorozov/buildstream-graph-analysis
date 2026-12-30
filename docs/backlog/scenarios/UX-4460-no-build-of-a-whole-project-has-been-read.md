# UX-4460: no build above 131 elements has been read, and most element kinds of a real project never were

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the owner's ask of 2026-12-30 for wider freedesktop-sdk tests | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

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

## Outcome (round 360, 2026-12-30) — 🟢 Done

**Premise:** held: six builds, all 783 elements built in one of them or more; the other 65 of the 848 are in the monthly capture.

```text
$ python3 docs/audits/data/round-360/whole.py unpack JOB.log FOLDER     # each job of Actions run 52775619210
$ python3 -I docs/audits/data/round-360/read.py FOLDER                  # cut to the columns that answer
giants-rust         asked   2 built   2 cut 0  tasks   5430 s, bga and bst around them  129 s = 2.3%  kernel 18648 s, missed 266 s = 1.4%  INTEL(R) XEON(R) PLATINUM 
giants-llvm         asked   3 built   3 cut 0  tasks  10196 s, bga and bst around them   45 s = 0.4%  kernel 38494 s, missed 320 s = 0.8%  AMD EPYC 9V74 80-Core Proc
giants-mixed        asked   6 built  13 cut 0  tasks   6043 s, bga and bst around them   71 s = 1.2%  kernel 22085 s, missed 466 s = 2.1%  AMD EPYC 9V45 96-Core Proc
the-rest            asked 389 built 389 cut 0  tasks   7290 s, bga and bst around them  282 s = 3.7%  kernel 27069 s, missed 1422 s = 5.3%  Intel(R) Xeon(R) Platinum 
above-libxml2       asked 383 built 370 cut 4  tasks  17711 s, bga and bst around them  236 s = 1.3%  kernel 64289 s, missed 1531 s = 2.4%  AMD EPYC 9V74 80-Core Proc
above-libxml2-pool  asked 383 built 383 cut 0  tasks  10999 s, bga and bst around them  207 s = 1.8%  kernel 39007 s, missed 1396 s = 3.6%  AMD EPYC 9V45 96-Core Proc
the-rest and above-libxml2 together: missed 3.2% of 91358 s
an element's CPU without the pool over its CPU with it, 238 elements: median 1.65
```

### The five sentences

1. **Right.** All six left a report, the one that SIGINT stopped after 4 h 55 min included.
2. **Right.** 3.2% of 91,358 s is missed in the two together, but 5.3% in `the-rest` alone.
3. **Wrong.** Ten elements miss 20% to 29%. All are of the kind `autotools` and none runs `go` or `mold`. What is missed grows with the number of processes (correlation 0.95 over the 330 elements of `the-rest`), about 1.5 ms for each, and a shell's forks that run no program give the same on a small script (`UX-4463`). Elements that run `go` miss 5% to 12%.
4. **Right.** 0.4% to 3.7% of the snapshot's time is not the build's, and `bga snapshot` peaks at 1.5 GB. The peak of 3.6 GB is `bga view --export` reading a log of 932,031 processes, before it failed by `UX-4461`.
5. **Right.** With the pool all 383 built. Without it 370 did and four were cut by the stop; nothing failed by itself.

### Read badly

| what | task |
|---|---|
| no page and no timeline over a shared build root | `UX-4461`, `UX-4462`, done here |
| a shell's own forks: up to 29% of an element's CPU | `UX-4463` |
| an element that queued for a core is called waiting | `UX-4464` |
| one line names all 389 targets; meson's probe folders pass for sources | `UX-4465`, `UX-4466` |
| after a stop, 17,155 processes named by a folder | `UX-4467` |
| a chain of 121.6% of the build, through cached elements | `UX-4468` |
| a stop told as four failures | `UX-4469` |

**Not answered: what the pool saves.** It took 3.1 h where the build without it was stopped at 4.9 h, but GitHub gave the two runs different processors. The same element cost 1.65 times the CPU without the pool, median of 238, so most of the difference may be the machine.

**Not kept:** the raw process logs. So the page of the 389 elements was written again only from the report: 1,210 KiB in 2.8 s.

**Mutation:** none, because this is a reading and has no guard. The sentences were pushed before the first long build began (`fdsdk@133acabd`, run 52775619210), so they could not be fitted to it.
