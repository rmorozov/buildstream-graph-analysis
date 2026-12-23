# UX-2667: a lull beside an ended large job narrows the pool until its element ends

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-2610`'s breaker pass 6 (round 249) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_patched_pool_fits_the_memory.py`

## Motivation

While few elements are ready, tokens stand unread, and the memory gate takes them on its sum: the largest job of any live
element, though it has ended, times the pool. The pool stays there until that element ends. Main and `UX-2610`'s gate do
the same. 118 GiB, 16 builders, a live element whose one 16 GiB job is over, 40 s lulls every 4 min (the breaker's
`brk6/b_builds.py`, on the project drive under `memory-limit-round-249/drivers/`; the real `PoolController`, scripted
`/proc`, 25 min):

```text
main   no lull 16.0 builds, 1182 elements    lulls 5.4 in the last 5 min, 470 elements
main   the same, a 30 GiB job                lulls 1.9, 242 elements
```

With `UX-2610`'s gate a real shortage does it too: 60 s of one, and the same build keeps 6 of 16 builds, 1 beside a 45
GiB job, until that element ends; main never shrank there.

## Decomposition

surfaces: `tools/jobserver/memory.py` (`over`, `withhold`)
guards: a lull beside an ended large job, then all ready; `UX-1134`'s wide phase after one compile still drained
gap: the gate cannot tell a link that ran once from the first of many compiles
track: none until a wide host's ledger shows the cost (round 273)

## Decision

```text
Route:     The owner's, 2026-12-23: a slot is taken at a constant, not at the largest job. Refined here: at the largest job seen or
           4 GiB, whichever is less. One of them is taken at the largest job, since one more may come, and every other running job
           past the cap at what it holds. The whole is never above every slot at the largest, so on one
           reading no token goes that main keeps, and with no job past 4 GiB the pool reads as main's.
           The byte that hands a freed token to a ready build (UX-2670) keeps main's sum: a giant that ran once still takes no
           token a build freed. `--jobserver-slot-memory GIB` moves the cap; it needs `--bst-patch jobserver`.
Bar:       Moved by the owner: after a large job and a lull, a build may be killed where main's narrowed pool lives.
Rejected:  A flat 2 GiB: on 28 GiB and 16 slots it keeps 13 where main keeps 8, and jobs of 2.8 GiB, the size UX-1134 saw killed, are
           killed again. A check as a job starts, and any rule on what ran: the next jobs can take every token kept before their size
           is read (### Round 273). Taking held tokens as a job grows: saves attack 5 at 48 s of growth, not at 15 s, and never 2.
Files:     tools/jobserver/memory.py, tools/jobserver/controller.py, tools/bst_native_build_tracer.py
Guard:     tests/unit/test_the_patched_pool_fits_the_memory.py: the pool left after a lull; the cap takes no token the largest would leave.
Mutation:  `slot = largest` in `_need`; drop its outer `min(..., largest * jobs)`.
Class:     product
Invariant: On one reading, over(pool) and withhold(pool) with a cap never act where main's do not; with no job past the cap the run is
           main's. An added kill needs a live element to have shown a job past the cap. While it lives, it also needs a job past the cap
           larger than the pool was cut for, or two at once, or memory taken from outside. Once it ends, a wave at the cap is enough.
Proof:     cap.py under memory-gate-round-273/layer-1/ on the project drive, main and the patch on the same scripted hosts; a1.py and
           fz.py under its architect/: 1,761 random runs, 102 added kills, 0 in the 537 with the element live and no later job past
           4 GiB; 479 more with one giant at a time, no kill.
```

## Attacks

Round 261 built one route and its breaker killed it before the merge; nothing landed. The route: a job past 3 GiB that no tick
saw run for a minute stands for the most of them its element ran at once, one for each element live since then and one in
reserve, not for every slot. It gave back the builds above (471 to 1046 elements beside a 16 GiB job) and got builds killed
that main brings through:

| # | input | main | the route |
|---|---|---|---|
| 1 High | one element runs two 6 GiB jobs alone; 5 min later its make goes wide with them. 58 GiB / 16 | pool 7, 16.2 GiB free | pool 14, OOM at 468 s |
| 2 High | the large job runs alone, then builds turn over and 20 of 32 compile one 6 GiB job each. 118 GiB | pool 17, 10 GiB free | pool 31, OOM at 233 s |
| 3 High | 8 at once, then the element's second sandbox starts 1 s after the first ends. 58 GiB | pool 7 | pool 14, OOM at 708 s |
| 4 High | a 5 GiB job with no END line, lulls, 28 GiB | 964 builds | 545 builds |

3 and 4 are slips of the prototype. 1 and 2 are not: they are the route. What an element ran does not bound what it, or one
that joined later, runs next, and an unread token is one its make can take at once. `UX-2610`'s passes 5 to 8 met the same wall
from three other sides. A next route needs a signal of what is about to run (the plan's peak per element, `UX-850`), not another
reading of what ran. The patch, its guard and the breaker's drivers: `/mnt/project-files/lane-p-round-261/memory-gate/`.

### Round 273, the slot cap

The breaker against the first form of the cap (`94da63e08`), where a large job counted at what it held and no room was kept for its
growth; real `PoolController`, scripted `/proc`; "main" is the tree before the cap. Each comes after a lull.

| # | input | main | first form | now |
|---|---|---|---|---|
| 1 High | one 40 GiB job beside 3.5 GiB ones, 118 GiB / 32 | lives, pool 0 | OOM at 112 s, pool 27, 3 of 3 seeds | lives, pool 18, 15 GiB free, 3 of 3 |
| 2 High | small jobs for 10 min, then 4 of 30 GiB on 118 / 32, or 3 of 20 GiB on 58 / 16 | lives, pool 1 to 2 | OOM at 720 s | OOM at 721 to 723 s |
| 3 Medium | 5 GiB jobs in turn beside 3 GiB builds, 28 GiB / 8 | no moves | 17 moves, 16 back | no moves |
| 4 Low | `--jobserver-slot-memory 1e300` | no such flag | a traceback | refused |

1 and 3 fell to one change: one slot is taken at the largest job even when none runs. 2 stays, and is the bar the
owner moved: the giants alone pass the memory (120 of 118 GiB) or leave none for the rest, and main is killed by them with no lull.

A second pass, on that change (`eca054c08`), all on 118 GiB / 32 after a lull; "no lull" is main with the same jobs and no lull first:

| # | input | main | main, no lull | the cap |
|---|---|---|---|---|
| 5 High | a 5 GiB job seen, then one of 30 GiB beside 3.5 GiB ones | lives, 15 GiB free | OOM at 15 s | OOM at 113 s |
| 6 High | a 20 GiB job seen, then two beside 3.9 GiB ones | lives, 43 GiB free | OOM at 74 s | OOM at 114 s |
| 7 Medium | a 40 GiB job seen, three jobs crossing 4 GiB and back | 0 turns, 84 builds | - | 15 turns, now 0; 500 builds |

7 was the largest job's size charged for each job past the cap; it is now what the job holds. 5 and 6 stay: what runs passes the memory
(30 + 27 x 3.5 GiB of 118), and main lives only because the lull had narrowed it. The architect's pass added three of that kind:

| # | input | main | the cap |
|---|---|---|---|
| 8 High | a 6 GiB job seen, a lull, then every slot runs 4.3 GiB, 118 / 32 | lives, 41 GiB free | OOM, pool 27 |
| 9 High | 5 GiB seen, a lull, one 40 GiB beside small jobs, then another beside 3.5 GiB ones, 118 / 32 | lives, 12 GiB free | OOM, pool 27 |
| 10 Medium | 10 GiB seen, a lull, its element ends, 28 s later every slot runs 3.9 GiB, 58 / 16 | lives, 10 GiB free | OOM, pool 15 |

Main without its lull drain dies in 100 of the 102 random runs where the cap adds a kill, and ends with 0.3 and 2.2 GiB free in the
other two. A larger `--jobserver-slot-memory` is the user's way out; a limit on links (`UX-3041`) would close 2 and 6. Lockstep fuzz, 270,000 ticks, caps from 1 byte to 100 GiB: never "unread" where main is not, and no difference
with no job past 4 GiB.

### Round 273, no rule on this build's past

One element ran one giant and a lull drained the pool. How much wider than main may it stay, if the next jobs are all giants
(real `PoolController`, scripted `/proc`; `m1_margin.py`, `m4_newcomers.py`)?

```text
memory / slots / giant       main's pool   killed from: one element goes wide   each newcomer runs one
58 GiB / 16 / 6 GiB          7             10                                   9
28 GiB / 16 / 3.2 GiB        6             9                                    not run
118 GiB / 32 / 6 GiB         17            20                                   19
118 GiB / 32 / 16 GiB        5             8                                    7
```

The gate reads the same in that future and in the harmless one, so any rule on the past alone may keep one token more than main.
Main is killed by the same future when no lull came first (`k3_builds.py`: 16 giants, 58 GiB, OOM at 211 s): its safety
here is the lull's side effect, not a promise.

**The plan's peaks.** An earlier capture's job sizes, the drain waived while the pool + 2 largest of them fit (`m2_plan.py`,
`m3_builds.py`). A right plan ends the Motivation's case at 16 builds outside lulls, 1043 elements against 471, and no kill.
A stale one, one giant recorded and many run, is killed at 409 s where main lives. An incremental build runs only what
changed, so its plan is stale; only a cold rebuild of one commit has a right one. Today's plan holds one peak per element and
no count, which reads as main, and `--plan` is refused beside the patch.

**Suspending the growth** (the advisor's, model only: `wf.py`, `f1.py`, `f2.py`). No drain; `SIGSTOP` the large jobs whose
remaining growth does not fit, largest first to run. 58/16/6 GiB: pool 15 and 80 giants in 10 min, main 7 and 63. It is killed
where a job outgrows the tick: 16 GiB in 1 s, where main lives, or 6 GiB in 2 s read 1 s late. Not tried on real sandboxes.

**A check as a job starts** (Ruslan's: `make -l`'s place, memory for load; model only: `ws.py`, `s1.py`). The pool never drains; a
job starts if free memory, less what each running job may still grow to, holds one more of its size and one in reserve. By
command, a job's size is the largest that command has shown. 118 GiB / 32 / 16 GiB, giants over 60 s; mean jobs, or the kill:

```text
the past, then the next 10 min            main    free memory alone   less claims   less claims, by command
lull, small jobs                          5       31                  7             31
lull, giants of the same command          5       OOM                 7             7
lull, giants of one never seen large      5       OOM                 7             OOM
no lull, small jobs                       31      31                  7             31
no lull, giants of the same command       OOM     OOM                 7             7
no lull, giants of one never seen large   OOM     OOM                 7             OOM
```

58/16/6 GiB and giants grown in 1 s end the same, bar the claims column's small jobs (9 to 12). By command it is the first route to
give the width back and end a kill main has; it adds one, a command first large after a lull, side by side. Plain `-l` reads no
claims, so it herds. Unmodified make 4.3 and ninja 1.11.1 obeyed a preloaded answer to their own `-l` question (`load-hook/`,
8 jobs to 5 and 6 where 3 were asked: the claim must be taken in the check). That question does not say which command is next.

**Its design, reviewed** (Codex, asked by the owner; the design and the drivers `codex.py`, `f6.py` are under `design/`). Every size known and
every job asking, it still kills builds main finishes:

| # | input | main | the design |
|---|---|---|---|
| 1 | 24 compiles of 448 MiB start, then 7 links of 16 GiB. 118 GiB / 32 | 6 jobs, 96 GiB | OOM: small jobs' growth is not charged |
| 2 | 7 links of 16 GiB, each with a 2 GiB child while it keeps its own | 6 trees, 108 GiB | OOM: a child in its parent's claim |
| 3 | jobs asleep at their peak for 2 s | 8 of 6 GiB on 58 GiB | the idle rule lets a tenth go, 60 GiB |
| 4 | a job that spins while it waits for a queued one | finishes | waits forever |
| 5 | the controller dies, 25 links queued | the pool stays narrow | all 25 go at once |
| 6 | the next jobs take 7 GiB where the largest was 6. 58 GiB / 16 | pool 7, 10.2 GiB free | OOM at 426 s |

Charging every job and every tree ends 1 and 2 (`codex.py`). 6 stays with any size read from the past: a rule that runs more jobs than
main is killed by jobs larger than it knew. So no width comes back under this row's bar, and the check can only be added inside main's
width, where a wait may end at any time because main would not have waited. 3 to 5 are reasoned, not run.

**On real ledgers** (`narrow.py`, 40 of round 249's, 4 cores, a pool of 3): nine drained a token on the sum, all of them the
memory stress projects, and the longest stood narrow for 18 s. None is a host where the case costs builds.

Drivers: `/mnt/project-files/memory-gate-round-273/`.
The commands, their arguments and their output: [round 273's runs](../../audits/round-273.md#runs).

## Required Fix

The Decision's route: a slot is taken at the largest job or 4 GiB, whichever is less, with room for one job of the largest size.

## Out of Scope

Held tokens, which already go only when memory is short.

## Acceptance Test

The case above ends at 16 builds outside its lulls; with no job past 4 GiB nothing differs from main; no token goes on a reading
where main keeps it (container).

## Outcome (round 273, 2026-12-23) — 🟢 Done

**Premise:** held, with the bar the owner moved. All readings are the real `PoolController` on a scripted host; no wide host was measured,
and in 40 real ledgers of 4 cores the longest narrow spell is 18 s.

### The gap and the close, measured

```text
$ python3 -c "from b_builds import *; g(BIG,0,1,LULL)"        118 GiB, 16 builders, 25 min; builds outside lulls, elements done
                          main            here
16 GiB job, lulls         6.0,  471       16.0, 1048
30 GiB job, lulls         2.0,  242       16.0, 1049
16 GiB job, no lull      16.0, 1182       16.0, 1190
$ python3 cap.py HOST SIZE 4                                   small jobs at once after one large job and a lull
118/32, 16 GiB            5               24
58/16, 6 GiB              7               12
28/16, 16 GiB             1                2
28/16, 2.8 GiB            8                8
```

The kills it adds are attacks 2, 5, 6 and 8 to 10.

### Mutations verified red and reverted (12)

| mutation | reddened |
|---|---|
| `slot = largest`; `over` on main's sum; the cap at 8 GiB | `test_a_lull_after_one_large_job_keeps_what_a_slot_may_need` and 3 more |
| no room for one job of the largest size | the same and 2 more |
| other running jobs uncounted; the largest of them twice | `test_every_running_large_job_is_taken_at_its_own_size` |
| each running job past the cap as the largest | `test_a_job_just_past_its_slot_moves_no_pool` |
| no `min` with every slot at the largest | `test_the_cap_takes_no_token_the_largest_job_would_leave` |
| `binds` on the capped sum; the next job at the largest | `test_an_ended_giant_lets_the_pool_widen_but_not_take_a_freed_build_token` |
| the flag's size dropped; no lower bound on it | `test_the_cap_is_the_captures_to_set`; `test_a_cap_that_is_no_size_is_refused` |

**Deviation:** the Acceptance Test asked for the futures of `### Round 273` to end as on main; that and the width exclude each other
(its case 6), and the owner chose the width. `UX-3041` and `UX-3042` carry the other two layers.
