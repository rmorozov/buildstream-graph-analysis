# UX-2667: a lull beside an ended large job narrows the pool until its element ends

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-2610`'s breaker pass 6 (round 249) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the limit as it stands is held by tests/unit/test_the_patched_pool_fits_the_memory.py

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

None is known that meets the bar, no kill where main finishes. The limit stays until one is, and
`test_a_lull_after_one_large_job_keeps_no_more_than_every_slot_may_need` holds it: round 261's route passed the 236 tests
of the gate and the pool, and fails this one.

The bar and the width exclude each other (`### Round 273`, case 6), so the next step is the owner's: keep the bar and add the start check
inside today's width, against the kills main has with no lull, or let a named opt-in run wider and accept a kill where sizes grow.
First the cost on a real wide host (`observe/observe.py --ledger --trace` on the project drive, or `UX-3040`).

## Out of Scope

Held tokens, which already go only when memory is short.

## Acceptance Test

The case above ends at 16 builds, `UX-2610`'s case G still drains to 8, and the futures under `### Round 273` end as on main
(container).
