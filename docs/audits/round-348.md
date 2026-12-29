# Round 348 - the review gate on a second series of real builds

Run on 2026-12-29 on `claude/project-thread-rwv3ok`, base main `889c09d18`, judged by the rule as main has it at `b2c03797a`. The second thread of the batch the owner chose that day: 50 jobs on GitHub's free runners, Actions run 52541353410.

```text
closed        UX-4220 (High)
filed, open   UX-4221 (High), UX-4222 (Low); UX-4223 to UX-4239 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The answer

| may `PILOT_ENFORCE=on` be set | unslowed builds red, bar 1 in 20 | slowed by 50% or more, red | |
|---|---|---|---|
| **reviews: no** | 2 of 9 here, 0 of 15 in the first series: 1 in 12 | 3 of 3 here, 6 of 6 there | it catches, but calls too often |
| **nights: yes, after the history below** | 0 of 4, and 0 of 16 when each night is judged by all others | 1 of 1 | one slowed night is little to go by |

- **A nightly needs** 10 finished builds for its elements, and 4 on the same kind of machine that built the same set for its total. It is the total and the efficiency gate that catch a slow night here, not the elements.
- **The limit was not moved.** At 1.25 no judged review of either series would be a false alarm, and four of the nine slowed ones would be within 0.05 of passing. That is choosing a limit by the answer.

## Why reviews are called slow with nothing wrong

An element's wall time depends on what else builds beside it, and that differs from review to review. In `fdsdk@58cdabf4`, `gtk3` built beside 2.6 other elements on average, where it usually has 1.4 to 1.8, and `gstreamer-plugins-base` beside 2.0 instead
of 1.0. It is a journey timed by the clock: the same road takes longer in traffic, and the clock cannot say whether the car got worse. A night has the same traffic each time, so there the clock is good: 0.98 to 1.01.

So `UX-4143` resolved one contradiction, builds of different sizes, and met the next: the same element in different company.

## CPU time does not have this fault

The capture already records the CPU seconds of each element. The same rule, fed with these (`by_cpu.py`):

| | history, each by the others | unslowed | slowed by 50% or more |
|---|---|---|---|
| reviews, series 1, wall | 0.76 to 1.13 | 0.76 to 1.08 | 1.25 to 1.84 |
| reviews, series 1, CPU | 0.97 to 1.06 | 0.98 to 1.02 | 1.18 to 1.40 |
| reviews, series 2, wall | 0.83 to 1.30 | 0.86 to 1.23 | 1.27 to 1.73 |
| reviews, series 2, CPU | 0.98 to 1.06 | 0.99 to 1.03 | 1.18 to 1.39 |
| nights, wall | 0.99 to 1.01 | 0.98 to 1.00 | 0.93 |
| nights, CPU | 0.98 to 1.01 | 1.00 to 1.01 | 1.09 |

By `UX-4143`'s own way of setting a limit, the first 5% step over the worst history build of series 1, the limit for CPU time is 1.10. Of the reviews of both series that gives 0 of 24 false alarms and 9 of 9 caught. It is filed as `UX-4221`, not done here. Three cautions:

- the slowdowns of both series are burnt CPU, but for the compiler flag, so CPU time must see them. An element that waits, on a network, a lock or a `sleep`, does not show in it;
- the limit of 1.10 was looked at on both series, so a first use of it is a reading again and not yet a rate;
- the slowed night, at 1.09, is under that limit. Its total catches it.

## The four sentences said before any build

1. *At most 1 of the 10 unslowed reviews is red, and each of the three slowed by 50% or more is.* Wrong: 2 are red. All three slowed ones are.
2. *No unslowed night is red, and the one slowed by 50% is.* Right, but not by its elements: they come to 0.93. The efficiency gate saw 16 points less of the machine in use. Its wall time grew by 27% and not 50%, for other elements built meanwhile; and those had less company, so they got faster, which is how the elements sum to less than usual.
3. *A small element at 2 or 3 times its time turns no job red and is named in each comment.* Half right: none is red, and 2 of 4 are named. The other two, `cups-base` both times, took 1.6 times their usual time, and naming starts at 1.75.
4. *All elements slower together: no review is red. A night is, but only on a kind of machine that has built 3 earlier nights.* Wrong for one review: the compiler flag does not slow each element alike, so one came to 1.16. The nights are as said: the flag's is red by
   its total (+29%), and the one with every element at twice its time landed on a CPU model that no night had used, so nothing judged it.

## What stays unseen

- **Every element slower at once, in a review**: x2.00 reads as 0.86. In CPU seconds that build's machine is 1.40 times as slow as the median of its CPU model, and the history's worst machine is 1.27. That is worth a sentence in the comment and not a red.
- **The same in a night on a new kind of machine.** With agents of one kind this does not arise.
- **A total that is "not judged" for the wrong reason**: with exactly 3 earlier builds on that kind of machine the comment says there are fewer than 3 (`UX-4222`).

## Every job

*Elements* is the time of the known elements over what their history predicts, limit 1.15; *CPU* the same from CPU seconds, which judged nothing. *Really slower* compares the summed element times with a build without the slowdown, just before on the same machine.
A `-` in a gate is "not applied".

| history job | builds | CPU | wall s | elements, wall | elements, CPU |
|---|---|---|---|---|---|
| `fdsdk@9bd310a8` | - | - | 25 | failed by itself, exit 255 | - |
| `fdsdk@a464be93` | 20 | Xeon 8370C | 659 | 1.30 | 1.06 |
| `fdsdk@2a2675bb` | 58 | EPYC 7763 | 2317 | 0.98 | 1.00 |
| `fdsdk@7b24e290` | 47 | Xeon 6975P-C | 963 | 1.08 | 1.00 |
| `fdsdk@f3bf8c49` | 13 | Xeon 8573C | 742 | 0.83 | 1.00 |
| `fdsdk@6f3bf6a0` | 14 | EPYC 7763 | 1100 | 0.98 | 1.00 |
| `fdsdk@3f4d6e37` | 26 | Xeon 8370C | 998 | 0.96 | 1.00 |
| `fdsdk@2e9586f2` | 10 | EPYC 9V45 | 210 | 0.98 | 0.98 |
| `fdsdk@fc52cba9` | 66 | EPYC 7763 | 3004 | 1.01 | 1.01 |
| `fdsdk@bd0fbde8` | 9 | EPYC 7763 | 311 | 1.10 | 1.02 |
| `fdsdk@a5bd310c` | 61 | EPYC 9V74 | 2166 | 0.98 | 0.99 |
| `fdsdk@c7b45df4` | 71 | EPYC 7763 | 2854 | 1.02 | 0.99 |
| `night01` | 59 | EPYC 7763 | 3014 | 0.99 | 1.00 |
| `night02` | 59 | EPYC 7763 | 3141 | 1.01 | 1.00 |
| `night03` | 59 | EPYC 9V45 | 1902 | 0.99 | 0.98 |
| `night04` | 59 | EPYC 9V45 | 1704 | 0.99 | 0.99 |
| `night05` | 59 | EPYC 9V45 | 1905 | 1.01 | 1.01 |
| `night06` | 59 | EPYC 9V74 | 2374 | 0.99 | 1.00 |
| `night07` | 59 | EPYC 9V74 | 2290 | 1.00 | 1.01 |
| `night08` | 59 | EPYC 9V74 | 2930 | 1.00 | 1.00 |
| `night09` | 59 | Xeon 8573C | 2542 | 1.00 | 1.00 |
| `night10` | 59 | EPYC 7763 | 3081 | 0.99 | 1.00 |
| `night11` | 59 | Xeon 8370C | 2627 | 1.01 | 1.01 |
| `night12` | 59 | EPYC 7763 | 3079 | 1.00 | 0.99 |

Each history build is put beside all others of its class.

| judged job | builds | CPU | wall s | really slower | elements, wall | total | efficiency | exit | named | elements, CPU |
|---|---|---|---|---|---|---|---|---|---|---|
| `fdsdk@951300aa` | 24 | Xeon 6973P-C | 695 | - | 1.14 | - | - | 0 | - | 1.02 |
| `fdsdk@5f4e2e33` | 12 | EPYC 7763 | 405 | - | 0.99 | - | - | 0 | - | 0.99 |
| `fdsdk@a56f991a` | 58 | EPYC 9V74 | 2031 | - | 0.96 | - | - | 0 | - | 1.00 |
| `fdsdk@58cdabf4` | 28 | EPYC 9V45 | 1553 | - | 1.19 **red** | - | - | 4 | gtk3, gstreamer-plugins-base, pipewire-base | 1.03 |
| `fdsdk@c9b041bd` | 15 | Xeon 6975P-C | 490 | - | 0.89 | - | - | 0 | - | 1.00 |
| `fdsdk@5f5ebb6f` | 57 | EPYC 9V74 | 1747 | - | 0.98 | - | - | 0 | - | 1.00 |
| `fdsdk@d8f7b24e` | 4 | Xeon 8573C | 1080 | - | - | - | - | 0 | - | - |
| `fdsdk@b52e32b5` | 54 | EPYC 9V45 | 1456 | - | 1.00 | - | - | 0 | - | 0.99 |
| `fdsdk@e6689c9a` | 14 | EPYC 9V74 | 360 | - | 0.86 | - | - | 0 | - | 0.99 |
| `fdsdk@a5eb956a` | 20 | Xeon 6975P-C | 432 | - | 1.23 **red** | - | - | 4 | pipewire-base, flatpak, modemmanager | 1.03 |
| `fdsdk@c424ddbf-slow50` | 55 | EPYC 9V74 | 2575 | x1.28 | 1.29 **red** | - | - | 4 | systemd-base | 1.19 |
| `fdsdk@25a22d66-slow50` | 15 | EPYC 7763 | 1244 | x1.48 | 1.27 **red** | - | - | 4 | pipewire-base | 1.18 |
| `fdsdk@3728bfb8-slow100` | 15 | EPYC 9V45 | 1007 | x1.95 | 1.73 **red** | - | - | 4 | pipewire-base | 1.39 |
| `fdsdk@783dba2b-one-x2` | 59 | EPYC 7763 | 2808 | x0.99 | 0.98 | - | - | 0 | - | 1.02 |
| `fdsdk@a5472d6c-one-x2` | 54 | Xeon 8573C | 2262 | x1.07 | 1.08 | - | - | 0 | gtk3 | 1.07 |
| `fdsdk@4abaaf58-one-x3` | 71 | EPYC 9V45 | 2137 | x0.99 | 0.99 | - | - | 0 | python3-dbus | 0.97 |
| `fdsdk@094beccb-all-x2` | 12 | EPYC 7763 | 1662 | x2.00 | 0.86 | - | - | 0 | - | 1.02 |
| `fdsdk@5f5ebb6f-all-flags` | 57 | Xeon 8573C | 2623 | x1.38 | 1.16 **red** | - | - | 4 | libcamera, gtk3, modemmanager | 1.20 |
| `night13` | 59 | EPYC 9V74 | 2398 | - | 0.98 | - | pass | 0 | - | 1.01 |
| `night14` | 59 | Xeon 8573C | 2088 | - | 1.00 | - | pass | 0 | - | 1.00 |
| `night15` | 59 | Xeon 8573C | 2545 | - | 0.99 | - | pass | 0 | - | 1.01 |
| `night16` | 59 | EPYC 9V74 | 2247 | - | 0.99 | - | pass | 0 | - | 1.00 |
| `night17-slow50` | 59 | EPYC 9V74 | 2868 | x0.95 | 0.93 | - | **red** | 5 | systemd-base | 1.09 |
| `night18-one-x2` | 59 | EPYC 9V45 | 1754 | x0.97 | 0.99 | - | pass | 0 | - | 1.01 |
| `night19-all-x2` | 59 | Xeon 6975P-C | 3320 | x1.79 | 1.04 | - | - | 0 | - | 0.90 |
| `night20-all-flags` | 59 | EPYC 7763 | 3968 | x1.28 | 1.03 | **red** | pass | 4 | - | 1.07 |

The live jobs ran 0.10.0's kit, whose total gate made some of them red; only the verdicts above count. The nights in five random orders of all sixteen unslowed ones, each judged as the newest: 80 of 80 pass, and nights 17 and 20 are red in 5 of 5.

## How to repeat it

```text
push run.txt on the branch the workflow names                               the builds, about 7 hours
rehearsal.py unpack LOG... OUT                                              from the job logs
verdicts.py OUT                                                             the judged jobs by the kit's own command, 20 s
replay.py OUT --history 'night??' --reviews 'night*' -- --elements-from-class 15      the nights in five orders, 50 s
element_times.py ... ; by_cpu.py                                            `element_times.json` from the logs; the rule by wall and by CPU, 2 s
```

`rehearsal.py` and `replay.py` are in [`data/round-344`](data/round-344), the rest in [`data/round-348`](data/round-348).

## Not read

- A slowdown that waits instead of computing. Machines other than GitHub's. A second project.
- More than one night slowed by half. A night beside a different set of cached elements.
- Overhead: read in round 344.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-4220 | closed, two filed | 850k | 150 | 495 m | $13.00 |
