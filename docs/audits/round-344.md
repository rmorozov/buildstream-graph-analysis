# Round 344 - the pilot kit on real freedesktop-sdk changes

Run on 2026-12-28 on `claude/project-thread-32nuje`, base main `acd1462e9`, the kit under test main at `78f1ffd4a`. Ruslan asked for the pilot batch of that day; this is its second lane. 40 builds on GitHub's free runners, Actions run 52351751745.

```text
closed        UX-4140, UX-4141 (both High, both filed here)
filed, open   UX-4142 (High), UX-4143 (High), UX-4144 (Medium); UX-4145 to UX-4159 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The answer

`PILOT_ENFORCE=on` is not reasonable for reviews that rebuild only what they changed. The bar was at most 1 in 20 unslowed builds red, and each build slowed by 50% or more red:

| | unslowed, of 16 | slowed by 50% or 100%, of 6 | slowed by 10%, of 1 |
|---|---|---|---|
| red as the kit was | 8 | 3 | 1 |
| red by the band alone, as the kit is after `UX-4141` | 3 | 0 | 0 |
| red with `PILOT_CROSS_HOST=on`, replayed as landed | 0 | 1 | 0 |
| the same, 5 random orders of the history | 29 of 80 | 13 of 30 | 1 of 5 |

- **Why**: the gate knows totals, and a total follows how much was built, 4 to 93 elements here.
- **What did separate them**: each element against its own earlier times (`UX-4143`). 15 of the unslowed reviews come to 0.76 to 1.08 of what the history predicts (one had too few known elements), the six slowed ones to 1.25 to 1.84, across all five CPU models. No limit was set before the reading.
- **The rest of the kit held**: every build kept its own exit code, the failed build was kept and judged nothing, the cancelled one left no process, and the 31 pairs with no added slowdown differ by 2.9% of the time in all (0.0% to 9.8% a pair).

## The four sentences said before any build

1. *More than half of the reviews are judged by the 1% rule or by nothing.* Right, barely: 12 of 23 by the rule, 11 by the band, none by nothing.
2. *The widest review is red with nothing wrong in it.* Right: `fdsdk@88462df7`, 93 elements, exit 4.
3. *A build slowed by 10% passes; one slowed by 100% is red after the same change, and not reliably after another.* Wrong for the 10%: it was red, for its baseline was the same change on the same CPU. The 100% part is half read: no such build
   landed on the CPU of its own change; after other changes one was red and two passed.
4. *So enforcing is not reasonable for reviews.* Right. A class that builds one set each time was not run.

## What else was found

- **The efficiency gate fails builds that did less.** Six unslowed reviews, 33% to 91% faster than their baseline, exit 5 (`UX-4142`).
- **"Within the band" is said of builds far over it**, in 7 of the 11 reviews judged by the band (`UX-4144`).
- **An enforcing pilot failed jobs on a rule that the band refuses to fall back on** (`UX-4141`, fixed). Read before any build, on 11 stored captures in ten orders each: 39 of 110 red by the 1% rule, 24 of them with no slowdown put in.
- **The kit without `exec` in the CI step does not get the cancel**: in a first run the build was still running after it. The kit's workflow and guide have the `exec`; the rehearsal's own step lacked it.
- **The first form of `UX-4160`** (PR 588 at `588@80883c5ea`) made 12 of the 16 unslowed reviews red. Its thread narrowed it; at `588@866651d6e` the verdicts on these reviews are main's.

## Overhead

31 pairs with no time added, `captured - plain` on one runner, every second pair in the other order:

```text
plain build         pairs    median    range           median seconds
under 700 s            15      5.7%    0.0% to 9.8%    29
700 to 1700 s           8      2.6%    0.7% to 5.6%    30
over 1700 s             8      2.6%    0.6% to 3.9%    72
```

Most of it is not the build: on the 23 reviews the captured step is 22 s longer than the build it recorded (16 to 35 s), which is `bst` starting and `bga` reading its record afterwards.

## Every job

`table.py` prints these from the job logs. A replay of the 23 reviews in the order they were built gives the live verdict for each.

| history job | re-keyed | CPU | plain s | captured s | ratio |
|---|---|---|---|---|---|
| `fdsdk@115e4e28` | 40 | EPYC 9V74 | 1593 | 1621 | 1.018 |
| `fdsdk@f8f5ac4f` | 76 | Xeon 8573C | 3241 | 3325 | 1.026 |
| `fdsdk@924ec9c1` | 40 | EPYC 9V45 | 1320 | 1342 | 1.017 |
| `fdsdk@2fcc2add` | 6 | EPYC 7763 | 403 | 432 | 1.072 |
| `fdsdk@ee1be12a` | 92 | EPYC 7763 | 4595 | 4715 | 1.026 |
| `fdsdk@8697c0ab` | 41 | Xeon 6975P-C | 1365 | 1375 | 1.007 |
| `fdsdk@0deedc89` | 92 | EPYC 9V74 | 3576 | 3603 | 1.008 |
| `fdsdk@e91026df` | 15 | Xeon 8573C | 632 | 664 | 1.051 |
| `fdsdk@f6c345e8` | 69 | EPYC 9V74 | 2461 | 2548 | 1.035 |
| `fdsdk@1aac82e1` | 6 | EPYC 7763 | 407 | 447 | 1.098 |
| `fdsdk@f2b9f405` | 56 | EPYC 9V74 | 2046 | 2059 | 1.006 |
| `fdsdk@227b9c95` | 6 | EPYC 9V45 | 421 | 436 | 1.036 |
| `fdsdk@0dfe9dce` | 9 | Xeon 8573C | 609 | 647 | 1.062 |
| `fdsdk@e810808c` | 4 | EPYC 7763 | 398 | 428 | 1.075 |
| `fdsdk@fa4949e8` | 6 | EPYC 7763 | 404 | 432 | 1.069 |
| `fdsdk@4b4d7044-fails` | 43 | EPYC 9V45 | - | 886 | - |
| `fdsdk@0deedc89-cancelled` | 92 | EPYC 7763 | - | 308 | - |

`fdsdk@4b4d7044-fails` ended with the build's 255 and `fdsdk@0deedc89-cancelled` with 130.

| review | re-keyed | CPU | plain s | captured s | added s | judged by | exit | job | baseline |
|---|---|---|---|---|---|---|---|---|---|
| `fdsdk@87690657` | 10 | EPYC 7763 | 1047 | 1106 | 0 | band | 0 | green | `fdsdk@fa4949e8` |
| `fdsdk@6cde2129` | 4 | Xeon 8573C | 283 | 303 | 0 | rule | 5 | red | `fdsdk@f8f5ac4f` |
| `fdsdk@7cd09efe` | 4 | EPYC 9V74 | 225 | 246 | 0 | band | 5 | red | `fdsdk@f2b9f405` |
| `fdsdk@6a433334` | 12 | EPYC 9V74 | 576 | 609 | 0 | band | 5 | red | `fdsdk@f2b9f405` |
| `fdsdk@bc252407` | 28 | EPYC 7763 | 1883 | 1957 | 0 | band | 0 | green | `fdsdk@fa4949e8` |
| `fdsdk@4b4d7044` | 43 | Xeon 6975P-C | 1186 | 1227 | 0 | rule | 0 | green | `fdsdk@8697c0ab` |
| `fdsdk@89073b4f` | 6 | EPYC 7763 | 663 | 694 | 0 | band | 0 | green | `fdsdk@fa4949e8` |
| `fdsdk@9ced9538` | 25 | Xeon 6975P-C | 887 | 920 | 0 | rule | 5 | red | `fdsdk@8697c0ab` |
| `fdsdk@5c59a84f` | 35 | EPYC 7763 | 2045 | 2116 | 0 | band | 0 | green | `fdsdk@fa4949e8` |
| `fdsdk@83c21584` | 17 | Xeon 6975P-C | 579 | 603 | 0 | rule | 0 | green | `fdsdk@8697c0ab` |
| `fdsdk@4868e6ac` | 17 | Xeon 6975P-C | 566 | 589 | 0 | rule | 0 | green | `fdsdk@8697c0ab` |
| `fdsdk@241505bb` | 40 | EPYC 9V74 | 1467 | 1488 | 0 | band | 0 | green | `fdsdk@f2b9f405` |
| `fdsdk@88462df7` | 93 | Xeon 6975P-C | 2984 | 3015 | 0 | rule | 4 | red | `fdsdk@8697c0ab` |
| `fdsdk@a0b8c904` | 6 | EPYC 9V74 | 341 | 341 | 0 | band | 5 | red | `fdsdk@f2b9f405` |
| `fdsdk@8697c0ab-again` | 41 | EPYC 9V45 | 1470 | 1533 | 0 | rule | 4 | red | `fdsdk@227b9c95` |
| `fdsdk@0dfe9dce-again` | 9 | Xeon 8573C | 604 | 637 | 0 | rule | 5 | red | `fdsdk@f8f5ac4f` |
| `fdsdk@8697c0ab-slow10` | 41 | Xeon 6975P-C | 1373 | 1543 | 137 | rule | 4 | red | `fdsdk@8697c0ab` |
| `fdsdk@8697c0ab-slow50` | 41 | Xeon 6975P-C | 1355 | 2062 | 678 | rule | 4 | red | `fdsdk@8697c0ab` |
| `fdsdk@8697c0ab-slow100` | 41 | Xeon 8573C | 1895 | 3825 | 1895 | rule | 5 | red | `fdsdk@f8f5ac4f` |
| `fdsdk@0dfe9dce-slow50` | 9 | EPYC 9V45 | 471 | 714 | 236 | rule | 4 | red | `fdsdk@227b9c95` |
| `fdsdk@0dfe9dce-slow100` | 9 | EPYC 7763 | 717 | 1484 | 717 | band | 0 | green | `fdsdk@fa4949e8` |
| `fdsdk@5c59a84f-slow50` | 35 | EPYC 7763 | 2111 | 3237 | 1056 | band | 0 | green | `fdsdk@fa4949e8` |
| `fdsdk@9ced9538-slow100` | 25 | EPYC 7763 | 1461 | 2971 | 1461 | band | 0 | green | `fdsdk@fa4949e8` |

## How to repeat it

```text
push run.txt on the branch the workflow names                                     the builds, about 6 hours
rehearsal.py unpack LOG... OUT                                                    from the job logs
table.py OUT; by_element.py OUT                                                   the tables
replay.py RUNS --orders 0 --history 'h_*' --reviews 'r_*' [-- --allow-cross-host]     RUNS links each job's folder with its wave as a prefix
```

The scripts are in [`data/round-344`](data/round-344).

## Not read

- A class that builds the same set each time. Machines other than GitHub's. A change to a compiler, cmake or python3, which does not fit a job.
- A slow build that has merged, on the narrowed `UX-4160`: in replays with `PILOT_CROSS_HOST=on` the next one, slowed by 100%, passed in 9 of 10 orders, as on main it did in 10 of 10. The totals hide it either way.
- Other widths of `PILOT_BAND_WINDOW`.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-4140, UX-4141 | both rows closed, three filed | 1463k | 204 | 622.8 m | $19.94 |
