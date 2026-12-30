# UX-4301: the clock names an element as much slower that only queued for a CPU

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-4221 | **Found by:** the third rehearsal, `UX-4300`, 2026-12-30 | **Serves:** R4, R6 | **Topic:** guards | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

Since `UX-4221` the clock only names an element, for a wait or a lost `-j`. It finds those, 8 of 8 reviews of [round 352](../../audits/round-352.md), and in wide reviews with nothing wrong it names elements too, `gstreamer` most often, that were built beside 2 or 3 others.
The sentence says that this may be so and leaves the reader to find out.

The capture can tell. It holds, for each element, how long its processes stood ready to run without a CPU (`cpu_time.per_element[].runq_us`). An element that waits or lost its `-j` does not queue; one in a crowd does:

```text
$ python3 docs/audits/data/round-352/queued.py BUNDLES VERDICTS
build               slowed    element                   x usual    wall s   CPU s   queue s per CPU s   beside
31e6f87a-waits      wait      flatpak-minimal           x2.91      215      118     0.04                0.3
8ed17246-waits      wait      modemmanager              x1.85      299      228     0.83                1.5
fddddf7e-waits      wait      gtk3                      x2.85      656      600     0.40                1.2
a297273e-no-j       serial    systemd-base              x2.38      820      815     0.01                0.0
5c35af9b-no-j       serial    gtk3                      x3.22      997      788     0.26                1.3
0d3bfc5b            normal    systemd-base              x1.83      1092     2131    0.91                1.8
94be1e0c            normal    gstreamer                 x1.92      301      309     1.65                3.0
cd57013b            normal    gstreamer                 x1.91      375      312     2.22                3.0
...  normal reviews 0.91 to 2.26 (10 builds), slowed ones 0.00 to 0.83 (8 builds)
```

## Decomposition

surfaces: `bga/by_element.py`
inputs: an element that waits, one without its `-j`, one in a crowd, one that waits in a crowd; a capture without the queue times
track: judgement: how much queueing explains how much of the time

## Required Fix

An element whose extra time is explained by its queue for a CPU is not named by the clock, or is named as crowded and not as slower. Any limit is set on rounds 344 and 348 and read on round 352.

## Out of Scope

What fails a job.

## Acceptance Test

On the bundles of the three rounds: at most 1 normal review names an element by the clock, and each of the 8 with a wait or a lost `-j` still does. Mutation: the queue time left out (red).
