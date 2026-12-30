# UX-4301: the clock names an element as much slower that only queued for a CPU

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4221 | **Found by:** the third rehearsal, `UX-4300`, 2026-12-30 | **Serves:** R4, R6 | **Topic:** guards | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_an_element_that_only_queued_is_not_named.py`
**Raises:** `bga/plane2.py`: whether an element's queue is known is asked by two modules, and both read it there.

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

## Decision

```text
Route:     what the queue added is taken off the element's time, and it is named where the rest is still x1.75 and 5 s over: the limit there is.
           added = (its queue less its usual queue on this machine) / (how many of its processes are usually at work or ready at once)
           the queue is summed over the processes, so 100 s of it over four at once is 25 s of the clock
Rejected:  a limit on queue seconds per CPU second: the two kinds lie at 0.83 and 0.91, so any limit is fitted to these builds
           share the queue among the processes at work now: an element that waits has few, and its small queue would excuse its wait
Unknown:   where this build or 3 earlier ones hold no queue times the element is named as before, with every cause
```

## Required Fix

An element whose extra time is explained by its queue for a CPU is not named by the clock, or is named as crowded and not as slower. Any limit is set on rounds 344 and 348 and read on round 352.

## Out of Scope

What fails a job.

## Acceptance Test

On the bundles of the three rounds: at most 1 normal review names an element by the clock, and each of the 8 with a wait or a lost `-j` still does. Mutation: the queue time left out (red).

## Outcome (round 356, 2026-12-30)

**The gap and the close**, by the kit's own command. No limit was set, so no round was used to fit one:

```text
$ python3 docs/audits/data/round-356/comments.py BUNDLES
                                                         9f097c90c   now
normal reviews that name an element by the clock, of 47         10     0
reviews with a wait or a lost -j that do, of 8                   8     8
nights with one, of 2                                            1     1
```

The usual time that each took, as the clock has it and without what the queue added, the two nearest of each kind:

```text
                                       clock    without its queue
58cdabf4         gstreamer-plugins     x2.26    x1.17      normal
4f056efc         gstreamer             x2.17    x1.13      normal
8ed17246-waits   modemmanager          x1.85    x1.85      waits, in a crowd
857e412d-no-j    libcamera             x2.06    x2.06      lost its -j
```

What it says now, where the queue is known: "it used no more CPU time to match and did not queue for a CPU that long, so it waited or ran fewer processes at once". In the slowed night `night24` four elements beside the slow one are no longer named, only the slow one.

`docs/audits/data/round-356/queue.json` holds the 25 readings, and the guard judges each.

**Mutations**, each alone, over the round's guards and four older ones:

```text
the queue time is left out                17 failed   shared among today's processes alone       2 failed
the usual queue is not taken off           2 failed   the machine is left out of the usual queue  1 failed
no queue recorded reads as none            2 failed   every cause is always offered              1 failed
a wait is always said                      2 failed
```

**Codex on PR 608:** one measured process made a partial sum the element's queue, so a wait was claimed though nine others' queue was unknown. The queue is now known only where no more processes are unmeasured than measured, the rule `core_starved` had, in one place (`plane2.queue_is_known`), for this build and each earlier one. Mutations: the unmeasured ones not counted, 2 failed; half of them not enough, 1 failed.

A second finding, on the join: the line denied more CPU time for an element whose CPU time doubled too, where one earlier build had used as much and so kept it unnamed. From x1.25 of its usual CPU time on, the line says that it may have done more work. Mutations: the growth not asked, 2 failed; asked from x1.1, 2; not asked where the queue is known, 1; every cause always, 3.

**Deviation:** the clock's verdict in a build without CPU times still counts the queue; those captures have no queue times either.
