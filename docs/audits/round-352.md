# Round 352 - the review gate by CPU time on slowdowns it had not met

Run on 2026-12-30 (the builds began the evening before) on `claude/project-thread-em6eva`, base main `79eccb311`, judged by the rule of `UX-4221` as pull request 601 has it at `3e9f61d38`. The second thread of the batch the owner chose that evening: 37 jobs on GitHub's free runners, Actions runs 52640527202 and 52663987760.

```text
closed        UX-4300 (High), UX-4302 (Medium)
filed, open   UX-4301 (Medium); UX-4303 to UX-4319 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The answer

| may `PILOT_ENFORCE=on` be set | normal builds red, bar 1 in 20 | slowed ones | |
|---|---|---|---|
| **reviews: yes, judged by CPU time** | 0 of 60 over three series; by the clock 6 of 60 | burnt CPU, 50% or more: 9 of 9 red. A wait or a lost `-j`: 0 of 8 red, 8 of 8 named in the comment | once 10 finished builds are kept |
| **nights: yes, as before** | 0 of 15 | one large element that burns CPU, waits or lost its `-j`: 5 of 6 red, over two series | 10 finished builds, 4 on the same kind of machine |

- **0 of 60 means under 1 in 20, just**: with that rate or a higher one, 60 builds without a false alarm have a chance of under 5%. 32 of the 60 were known when `UX-4221` was written; the 28 of this series alone, which nobody had seen, only say about 1 in 10 at most.
- **All of it is one project**, freedesktop-sdk, on one provider's machines. A first pilot stays report-only until it has its 10 builds anyway, and its own comments are then the check.
- **What a green review does not say**: that no element waits or lost its `-j`. The comment says it.

## Why the gate lets a wait pass, and why that is right

CPU time is the fuel a trip uses, and the clock is how long it took. A traffic jam and a red light cost time and no fuel. Judged by the clock, 5 of the 8 reviews with a wait or a lost `-j` would be red, and 6 normal ones too: it cannot tell a jam from a red light.
So CPU time fails the job and the clock only speaks. On this series the split holds, and it shows the next contradiction: the clock also speaks of the jam.

## The clock names elements that only stood in a queue

In 9 of the 28 normal reviews here the comment names an element as much slower by the clock, `gstreamer` nearly always, and in 1 of the 32 earlier ones. These are the wide reviews: 9 of the 10 that build 76 elements or more. The element was built beside 2 or 3 others.
The capture already holds what tells them apart, the time an element's processes stood ready to run without a CPU (`queued.py`):

| named by the clock, in a review | builds | seconds in the queue for each CPU second |
|---|---|---|
| nothing wrong | 10 | 0.91 to 2.26 |
| a lost `-j` | 4 | 0.00 to 0.26 |
| a wait | 4 | 0.04 to 0.40, and 0.83 where the element also had company |

Filed as `UX-4301`. It fails no job, but a comment that is wrong in one wide review after another is soon not read.
In 3 normal reviews the comment also suspects the machine, with no fault there (*the machine* in the table below).

## The four sentences said before any build

1. *At most 1 of the 28 normal reviews of this series is red, and at most 2 of all 60.* Right: none.
2. *No review with a lost `-j` or a wait is red.* Right: 0.90 to 1.01. A lost `-j` even uses less CPU time, for two threads no longer share a core.
3. *The comment names the element in each of the 4 reviews with a wait, and in at least 2 of the 4 with a lost `-j`.* Right, in all 8.
4. *No normal night is red. Both nights slowed by 50% are; the one by 25%, the lost `-j` and the wait only where 4 earlier nights ran on that kind of machine.* Half right. No normal one is.
   `night24-slow50` passes: `librsvg` burnt half the build's time more, but beside others, and the night took only 9% longer. Its elements come to 1.10, at the limit and not over it, and the comment names `librsvg`.
   The other four are red, `night27-waits` with only 3 earlier nights on its kind of machine.

It is the efficiency gate that catches those four: a night that waits or builds on one core leaves the machine idle. It needs a baseline of the same elements, so a review does not have it.

## Changed after the predictions

- **Two reviews were added**, `fdsdk@cd57013b` and `fdsdk@798668ba`, when 25 jobs were done and none was red. `fdsdk@cebf2633` does not build with its change undone (`python3-lxml`), and `fdsdk@ebf39077` builds too few known elements to be judged. Without the two it is 0 of 58.
- **The live jobs ran main's kit at `79eccb311`, report-only.** Only the verdicts below count.

## Every job

*Longer* compares the build with the one just before it on the same machine, without the slowdown. *Clock* is the elements' ratio by the rule before `UX-4221`, limit 1.15; *CPU* the one that judges now, limit 1.10. *Red* is by the gate as it is now.

| job | elements | CPU | wall s | longer | slowdown | clock | CPU | red | the comment says |
|---|---|---|---|---|---|---|---|---|---|
| `fdsdk@857e412d-no-j`, before | 13 | EPYC 7763 | 982 | - | - | 0.94 | 1.00 | - | - |
| `fdsdk@857e412d-no-j` | 13 | EPYC 7763 | 1222 | x1.24 | lost `-j` | 1.14 | 0.92 | - | clock: libcamera x2.06 |
| `fdsdk@31e6f87a-waits`, before | 9 | Xeon 6975P-C | 195 | - | - | 1.05 | 1.01 | - | - |
| `fdsdk@31e6f87a-waits` | 9 | Xeon 6975P-C | 328 | x1.68 | waits | 1.58 **red** | 1.00 | - | clock: flatpak-minimal x2.91 |
| `fdsdk@433c5cc8-waits`, before | 44 | Xeon 6975P-C | 1518 | - | - | 1.14 | 1.02 | - | - |
| `fdsdk@433c5cc8-waits` | 44 | Xeon 6975P-C | 2092 | x1.38 | waits | 1.32 **red** | 1.00 | - | clock: gstreamer-plugins-base x10.20 |
| `fdsdk@d0b9a427-no-j`, before | 19 | 8573C | 471 | - | - | 1.23 **red** | 1.04 | - | - |
| `fdsdk@d0b9a427-no-j` | 19 | 8573C | 697 | x1.48 | lost `-j` | 1.41 **red** | 0.95 | - | clock: pipewire-base x3.10 |
| `fdsdk@8ed17246-waits`, before | 55 | Xeon 6973P-C | 1380 | - | - | 1.03 | 1.01 | - | - |
| `fdsdk@8ed17246-waits` | 55 | Xeon 6973P-C | 1382 | x1.00 | waits | 1.04 | 1.01 | - | clock: modemmanager x1.85 |
| `fdsdk@fddddf7e-waits`, before | 19 | EPYC 9V45 | 1040 | - | - | 1.08 | 0.98 | - | - |
| `fdsdk@fddddf7e-waits` | 19 | EPYC 9V45 | 1117 | x1.07 | waits | 1.08 | 0.98 | - | clock: gtk3 x2.85 |
| `fdsdk@a297273e-no-j`, before | 53 | EPYC 9V45 | 1376 | - | - | 0.97 | 0.96 | - | - |
| `fdsdk@a297273e-no-j` | 53 | EPYC 9V45 | 1825 | x1.33 | lost `-j` | 1.19 **red** | 0.90 | - | clock: systemd-base x2.38 |
| `fdsdk@5c35af9b-no-j`, before | 38 | EPYC 7763 | 2160 | - | - | 1.09 | 1.01 | - | - |
| `fdsdk@5c35af9b-no-j` | 38 | EPYC 7763 | 2219 | x1.03 | lost `-j` | 1.22 **red** | 0.98 | - | clock: gtk3 x3.22 |
| `fdsdk@3b2f93cc` | 7 | 8573C | 146 | - | - | 1.04 | 1.02 | - | - |
| `fdsdk@0d3bfc5b` | 85 | EPYC 7763 | 3470 | - | - | 1.25 **red** | 1.03 | - | clock: systemd-base x1.83 |
| `fdsdk@94be1e0c` | 95 | EPYC 7763 | 4446 | - | - | 1.16 **red** | 1.01 | - | clock: systemd-base x1.81, gstreamer x1.92, tpm2-tss x1.94 |
| `fdsdk@255c7c61` | 86 | EPYC 7763 | 3504 | - | - | 0.99 | 1.00 | - | clock: gstreamer x1.81; the machine |
| `fdsdk@efeb09ef` | 39 | Xeon 6975P-C | 1319 | - | - | 1.12 | 1.03 | - | - |
| `fdsdk@ebe34b92` | 41 | EPYC 9V74 | 1829 | - | - | 1.14 | 1.02 | - | - |
| `fdsdk@b088f980` | 55 | EPYC 9V74 | 1689 | - | - | 0.99 | 1.00 | - | - |
| `fdsdk@ce85f135` | 13 | EPYC 7763 | 323 | - | - | 0.91 | 0.99 | - | - |
| `fdsdk@bd0b0d31` | 15 | Xeon 6975P-C | 493 | - | - | 1.00 | 1.01 | - | - |
| `fdsdk@66d917b0` | 43 | EPYC 9V74 | 2314 | - | - | 1.12 | 1.01 | - | - |
| `fdsdk@a476261e` | 85 | EPYC 9V74 | 2513 | - | - | 1.07 | 1.01 | - | clock: gstreamer x1.96 |
| `fdsdk@ebf39077` | 4 | Xeon 6973P-C | 107 | - | - | - | - | - | - |
| `fdsdk@aa15c039` | 11 | EPYC 9V45 | 262 | - | - | 0.96 | 0.99 | - | - |
| `fdsdk@4f056efc` | 84 | Xeon 6975P-C | 2118 | - | - | 1.18 **red** | 1.03 | - | clock: gstreamer x2.17 |
| `fdsdk@869e74a4` | 45 | 8573C | 2030 | - | - | 1.08 | 1.01 | - | - |
| `fdsdk@af7a0816` | 86 | Xeon 6975P-C | 2011 | - | - | 1.12 | 1.01 | - | clock: gstreamer x2.04 |
| `fdsdk@eb6082c6` | 76 | EPYC 9V74 | 2472 | - | - | 1.01 | 1.01 | - | - |
| `fdsdk@3ba5bbe1` | 76 | 8573C | 2599 | - | - | 1.09 | 1.00 | - | clock: gstreamer x2.01 |
| `fdsdk@442a4b2a` | 7 | EPYC 9V74 | 141 | - | - | 1.06 | 1.02 | - | - |
| `fdsdk@cd57013b` | 130 | EPYC 7763 | 5858 | - | - | 1.08 | 1.00 | - | clock: gstreamer x1.91; the machine |
| `fdsdk@798668ba` | 131 | EPYC 7763 | 6139 | - | - | 1.05 | 1.01 | - | clock: gstreamer x1.85; the machine |
| `night23-slow50`, before | 59 | EPYC 7763 | 3099 | - | - | 1.01 | 1.00 | - | - |
| `night23-slow50` | 59 | EPYC 7763 | 4509 | x1.45 | burns CPU | 1.18 **red** | 1.15 | **red**: elements, total, efficiency | red: gtk3 x2.72 |
| `night24-slow50`, before | 59 | EPYC 9V74 | 2343 | - | - | 1.00 | 1.00 | - | - |
| `night24-slow50` | 59 | EPYC 9V74 | 2558 | x1.09 | burns CPU | 1.24 **red** | 1.10 | - | CPU: librsvg x1.59 / clock: libcamera x2.00, pipewire-base x1.84, wireplumber x1.94 |
| `night25-slow25`, before | 59 | EPYC 9V74 | 2296 | - | - | 1.00 | 1.00 | - | - |
| `night25-slow25` | 59 | EPYC 9V74 | 2401 | x1.05 | burns CPU | 0.89 | 1.04 | **red**: total, efficiency | CPU: systemd-base x1.30 |
| `night26-no-j`, before | 59 | EPYC 9V74 | 2198 | - | - | 0.99 | 1.00 | - | - |
| `night26-no-j` | 59 | EPYC 9V74 | 2543 | x1.16 | lost `-j` | 0.89 | 0.91 | **red**: efficiency | - |
| `night27-waits`, before | 59 | EPYC 9V45 | 1938 | - | - | 1.00 | 0.99 | - | - |
| `night27-waits` | 59 | EPYC 9V45 | 2789 | x1.44 | waits | 1.16 **red** | 0.98 | **red**: efficiency | clock: gtk3 x4.00 |
| `night21` | 59 | Xeon 6973P-C | 1846 | - | - | 1.00 | 1.02 | - | - |
| `night22` | 59 | EPYC 9V74 | 2299 | - | - | 0.98 | 1.00 | - | - |

## How to repeat it

```text
push run.txt on the branch the workflow names                      the builds, about 5 hours
rehearsal.py unpack LOG OUT                                        a job's whole bundles, from its log
verdicts.py BUNDLES                                                every judged build of the three series by the kit's own command, 1 min
queued.py BUNDLES VERDICTS                                         the elements that the clock names, and their queue
```

`rehearsal.py` is in [`data/round-344`](data/round-344), the rest in [`data/round-352`](data/round-352). The workflow also read back the whole bundles of rounds 344 and 348, which GitHub deletes after two weeks.

## Not read

- A second project, and agents that run several builds at once.
- An element that waits a little: the smallest wait here doubled its time.
- A compiler change in a review, which slows every element: round 348 has one.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-4300 | closed, one filed | 966k | 113 | 325.3 m | $12.82 |
