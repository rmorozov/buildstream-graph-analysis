# UX-2610: the patched memory gate counts each build twice

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-2211`'s design (round 245, 2026-12-22) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_the_patched_pool_fits_the_memory.py

## Motivation

`MemoryGate` sizes the memory a pool may use as `per_job x (pool + live + 1 + reserve)`, `live` the running sandboxes,
each with an implicit slot no token names. Under `--bst-patch jobserver` each build's token *is* that slot (one build
rides bst's free one), so the pool's jobs are `pool + 1` whatever `live` reads. A real `PoolController`, 8 live builds
on 8 cores, 1 GiB a job, 12 GiB in all, pool 7 (`maink.py`, in `UX-2211`'s `### Reproduce`):

```text
patched  withhold(7) -> rss_over  1 GiB x 17 > 12 GiB     over(7) -> True
truth    8 jobs run; the next one and the reserve make 10 GiB, which fits
```

So a patched build on a host with less than about 2 GiB a core for a 1 GiB job is held, and `rss_over_width` withdraws
tokens that fit.

## Decomposition

surfaces: `tools/jobserver/memory.py` (`withhold`, `over`), `tools/jobserver/controller.py` (names the mode)
guards: `tests/unit/test_the_pool_withholds_for_measured_rss_with_no_plan.py`
gap: the gate has one implicit-slot rule for two pools that count differently
track: `UX-2211`'s Decision names the parameter (`implicit`: `live` stock, 1 patched, 0 admission)

## Decision

One Decision for `UX-2610` and `UX-2660` to `UX-2666` (round 249): each changes the memory gate's sums under the patch or
what a tick does with them. This is v11; what v1 to v10 lost to is under `## Attacks`.

```text
                                                main                      the route
A 8 live 1 GiB, 12 GiB, pool 7                  over, rss_over 1x17       fits
B 16 live, 0.5 GiB free, scheduler holds all    31, hold in_band          withdraw_held rss_over_width, 1 ticket out
C a 30 GiB job unfinished, 2 GiB free           fits                      over
D 6 GiB link + 15 x 1 GiB, 118 GiB              over past pool 5          held tokens fit at 31, unread ones at 20
E pool 31, since 10, 118 GiB free, a job 10 MiB past
  its element's peak, five minutes              10, rss_unsettled         14
F an ended 40 GiB element's pid, reused         over                      fits
G a 2.8 GiB job over, 28 GiB, 14 of 15 unread   15 -> 8                   15 -> 8 (v6: 15)
```

A real patched build (4 CPUs, 15 GB; one element peaks at 2.5 GB, frees it and idles 45 s beside three compiles) read
`over` on 173 of 177 ticks with 10.9 GB free: harmless on main only because no ticket is posted. So the sum and the
ticket land together.

```text
Revised:   (pass 2) High 1 and 3: a stock run keeps main's gate, both questions. High 2: END peaks no longer count for
           a withdraw; it asks what ran together at one tick, so jobs that never did never add up.
           (pass 3) High 1: a shortage someone else made is that tick's. High 2: active page cache under a cap is free,
           as MemAvailable has it. Medium 3: an unsettled add goes no wider than the pool has been.
           (architect) Processes outside the pool leave with no token, so they count in full; a stock run counts a
           reused pid as main does; a memory withdraw waits for a make's returned token.
           (pass 4) High 1: only a tick that was short is remembered, so RSS alone, which counts shared pages once per
           process, never makes a shortage; it can prolong a real one, for 60 s at most. Mediums 2 and 3: a token
           taken comes back beside a growing job.
           (pass 5) Highs 1 and 2 are one: v6 dropped main's sum and could be wider than main. Now the pool is main's
           sum's, less what short memory took: an unread token goes on that sum, which costs no build; a held one only
           for a short tick.
           (passes 6 to 8) One High each: whatever lets a token back past main's sum ends wider than main. Nothing does now.
Route:     Stock: main's gate, unchanged. Patched:
           Withdraw, an unread token (`over` says unread): main's sum at one implicit slot, the largest job x (pool + 1 jobs
           and one in reserve) > MemAvailable + live RSS, with every live job settled.
           Withdraw, any token (held): a tick is short when MemAvailable is under one more job like the largest running, at most 3
           GiB. A short tick's sizes are kept 60 s. Over: with only its pool + 1 largest jobs such a tick would be
           short again in the memory there is now (MemAvailable + live RSS). With an empty vault it posts the UX-2221
           ticket (cause rss_over_width, action withdraw_held) and, as the memory_psi withdraw, waits 0.1 s for a token
           a make returns: taken, the row is a withdraw. The ticket stays out, and the next tick reads it back or books
           it.
           Add (withhold), all of: 2 x the largest job, finished or running, <= MemAvailable (an element's jobs off the
           jobserver are in no pool); not over at pool + 1, asked also when nothing is live; that largest x (pool + 1
           jobs, the one added, one in reserve) <= MemAvailable + live RSS; and no live job above its element's every
           finished one. That last is waived for a token taken: the pool is under the widest it has been and has stood
           60 s, no such job is past 512 MiB, and since it last moved pool + 1 builds were live at one tick.
           Both: a decision row whose start is not the live pid's is an ended sandbox; a cgroup's active_file is free.
Rejected:  v1, one sum for both; v2, ended jobs' peaks for a minute; v3, a full tick for a minute; v4 and v5, what ran
           at any tick (Attacks). One token per new shortage since the pool last moved, on v4's sums (the architect's
           second choice): wider, 1,671 ticks over against 1,210 in five cases of 118 GiB, and pass 4's High 1 reads
           the same sums. A token back when what runs fits, each job at its element's largest (v6): the pool passes
           main's, and an element running one job of the many it will (pass 5). Sizing small elements below the largest for an add (v2): eight 6 GiB giants on 58 GiB, seven
           still configuring, pass the memory where main holds. Holding every unsettled element (main): the state is
           the normal one in a build of many elements (UX-2664). max_jobs as a bound on a joined element's jobs: a make
           on a jobserver is not bounded by its -j. Guessing a running job's end for a withdraw: that is v1. Opening
           the patched pool lower: it costs every build its width for the first minutes of one that would overrun; the
           owner's call, not taken. A reserve of 8 or 16 GiB: as many ticks over in the five turn.py cases tried, and
           up to 186 fewer jobs. The memory-pressure withdraw alone (Fable's comparison): main has it already, and it
           acts on a stall, not on a size. If a later pass finds a High in `_short`: one token per short tick since the
           pool last moved, no remembered RSS (same ticks over; a shortage every 50 s costs 16 builds down to 10). Past main's sum, a
           count of the tokens short memory took (v7, v8): the controller cannot see what a stock pool would have had
           unread. Past it, back to the builds that run (v9, v10): each token back starts one more, and it climbs.
Files:     tools/jobserver/memory.py tools/jobserver/controller.py docs/design/jobserver-protocol.md
           tests/unit/test_the_patched_pool_fits_the_memory.py
           tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py
Guard:     test_the_patched_pool_fits_the_memory.py: A to F, each pass's inputs, and the real TokenResources following
           the pool down to the width that fits, then staying there
Mutation:  implicit slots counted live under the patch; no post; unsettled hides over; no pace, or past the widest;
           start ignored; a tick's sizes not remembered, or never forgotten; no margin; an add that ignores the
           withdraw's test; what runs outside the pool left out; no wait, on either cause; every tick kept, not only a
           short one; a token back with a large job growing; unread ones kept till a short tick; a held one taken on the
           sum; one back past the sum, or beside a growing job whatever the builds; the opening width not known; a CPU withdraw that
           waits; any patched rule in a stock run
Class:     product (R5)
Invariant: UX-2140's stands: at most one ticket out, only the controller posts, |delta pool| <= 1 per tick, lose never
           mint. No add passes main's sum at one implicit slot. A stock gate answers as main's does. No add where the next tick would withdraw at the same readings. A
           withdraw for width only on sizes read together. Walk: test_the_pool_never_holds_more_than_its_ceiling.py's
           seeded walk, its gate stub left as it is.
Proof:     1. "How many metered jobs may run?" patched: pool + 1, the controller's own count; every build past bst's
           first holds a token (bst_scheduler.py). An element's jobs off the jobserver are not in it; the add's first
           test reads what they left free, and a withdraw credits only jobs among that tick's pool + 1 largest. 2.
           "Which elements are live?" the row's pid is in this tick's /proc scan with the row's start. 3. "How big is a
           job?" for a withdraw, the RSS read at one tick of the last 60 s; for an add also the hook's END peak, which
           exec carries over from a parent (`ru_maxrss`), so it can only hold an add too long or take an unread token. 4. "Will what ran come
           back?" a guess, bounded: 60 s, only the pool + 1 largest seen at once and all that no token frees, only
           where the tick was short, and against today's memory. 5. "Was the ticket spent?" UX-2140's Proof 2.
Modes:     stock auto, --plan's gate_memory: main's. Patched: everything. fixed: no gate.
Question:  none
Model:     opus medium
Amended:   (`UX-2670`, rounds 249 and 250 joined) "an unread token costs no build" held while a freed token went from build
           to build. Past `UX-2670`'s floor it rests in the vault for a ready build, and that build pays. So the floor is
           off while memory binds, and no token rests then; `UX-2670`'s `### Joined`.
Residual:  the pool opens at its ceiling, so the first set of large jobs, all started before the memory was seen full,
           is not held: sixteen 5 GiB cc1 giants on 118 GiB pass it on main and here. A running job is never stopped;
           the pool shrinks as jobs end. A job that grows from room to spare to none within one job's length is seen
           too late. A project whose builds keep the memory full stays narrow while they do. RSS counts a shared page
           once per process, so after a short tick with copy-on-write workers, even one someone else caused, the pool
           can read over for up to 60 s with memory free. When a large process exits between the
           /proc scan and the MemAvailable read, a tick can read over: at most one token, back a tick later (`heavy-fix4`,
           62.34 s; inferred from its rows). One shortage can take two tokens (pass 5, Low). A tick under
           memory pressure does not read the gate, so its sizes are not kept. After a real shortage, beside a live
           element whose ended job was a large share of the memory, the pool comes back no further than main's sum until
           that element ends: 118 GiB, 16 builds to 6 after 60 s and a 16 GiB job, to 1 with a 45 GiB one, where main
           keeps 16. Main falls there too in any lull (`UX-2667`). While jobs never settle, a shrunk pool comes back to the
           number of builds that run at once, not to its opening width.
           After a pressure burst, beside small settled jobs and a giant still configuring, the pool widens again and
           the giant then passes the memory, as on main (pass 6, Medium 2). While few elements are ready, unread tokens go beside an ended large job, as on main (`UX-2667`).
```

### Reproduce

`docs/audits/data/round-249-memory/`: `TREE=<checkout> python3 repro.py` is A to F; `turn.py` is builds that turn over
for 750 s against a memory they may pass, on the real controller and FIFOs with a scripted `/proc`; `makes.py` is
`UX-2666`'s real makes. "Over" is ticks of
3000 past the memory, "jobs" how many finished:

```text
jobs of        memory   main: over, jobs   the route: over, jobs, pool mean
2 GiB          118      0, 1314            0, 1314, 31.0
4 GiB          118      0, 1314            0, 1314, 31.0
6 GiB          118      373, 1314          67, 847, 21.2
6, 30% of them 118      0, 1314            0, 1314, 31.0
20, 5% of them 118      10, 1314           10, 1060, 25.5
2.8 GiB        28       406, 661           88, 366, 8.9
```

(A tick past the memory is an out-of-memory kill in a real build; the model carries on, so main's job counts there are
not a throughput.)

## Attacks

### Pass 1, on v1 (one sum for adds and withdraws)

Breaker design pass (opus; real controller, FIFOs and `TokenResources`, scripted `/proc`). new Highs: 2.

1. High · scale: `UX-1134`'s host (28 GiB free, 16 cores, pool 8), eight elements, seven still configuring at 50 MiB: v1
   took them at 50 MiB, the pool went 8 to 14 in 2 s, and 15 cc1 passed the memory at 225 s. main holds.
2. High · capacity: a build staging or caching is not live, so v1 counted its token as a job of the largest size, and
   the ticket now took it: one 20 GiB job on 118 GiB cut 16 builds to 4.0, one 40 GiB job to 1.0, with 72 to 92 GiB
   free; a 40 GiB job that ran 15 s did so for as long as its element lived.
3. Medium · unrun mode: an element running 32 processes of its own off the jobserver counts as one job; with 2 GiB free
   v1 added a token where main holds.

Held: 40 seeds, 24,000 steps of mixed causes, 345 rss tickets: vault + held + spent equal to the pool at every step. A
tick at 4,000 processes costs 72 ms against main's 71.

v2 on the same drivers: 1 survives at 8 of 8 (least free 5.8 GiB, as main); 2 keeps 16.0 builds and pool 31 in all 21
cases; 3 holds.

### Pass 2, on v2 (an add on the most each element may run, a withdraw on ended jobs' peaks for a minute)

Breaker design pass (opus, the same drivers and new ones). new Highs: 3.

1. High · capacity: a stock run opens at bst's `max-jobs`, so its width comes from adds, and v2 added while each cc1 was
   still small. Seed 8, one giant, 4 GiB cc1 growing over 2 min, 118 GiB: main stops at 27 tokens with 7.8 GiB free, v2
   passed the memory at 113 s with 32. The same under the patch from a seed of 8 or 16.
2. High · identity: jobs that never ran together were added up. 40 GiB links in turn, 30 s each, 118 GiB: 16 builds to 5.2.
   And Linux carries `ru_maxrss` across fork and exec: under the real hook a 300 MiB parent's `/bin/true` children ended
   at 309 to 313 MiB, so one 16 GiB driver starting a child a second cut 16 builds to 7.
3. High · unrun mode: v2 let an unsettled job count in a stock `over`, times every token: an unfinished 12 GiB link on
   118 GiB took the pool from 31 to 7.

Held: 40 seeds of mixed causes, 24,000 steps, the books balanced at each; pass 1's cases as main; at most one reversal
in 2,500 ticks.

v3 on the same drivers: 1 stock is main's gate, and patched, over 48 cases of 1, 4 and 8 giants, 2.8 to 6 GiB, on 28, 58
and 118 GiB, passes the memory in the 9 where main does and no other; 2 keeps 16.0 builds and pool 31 in all 14 cases;
3 reads as main.

A real build on v2 (the testing thread, 4 builders, a 13 GB cgroup, sixteen elements of a 1 GB and two 2.7 GB jobs): 5
withdraws, all from a ticket, the pool 3 to 1 and back, the ledger balanced; the one-peak build kept its pool.

### Pass 3, on v3 (a tick over the memory counts for a minute)

Breaker design pass (opus). new Highs: 2.

1. High · ordering: 0.2 GiB free for one tick, by something other than the builds, on 118 GiB: every build that ended in
   the next minute lost its token, 16 builds to 9, back after 62 to 246 s; every 50 s, to a mean of 5.4.
2. High · capacity: in a capped cgroup active page cache counted as used. 28 GiB cap, 20 GiB of cache, 2 GiB jobs: 8
   builds to 3.6. A real 1.5 GiB v1 cgroup read 482 MiB free with 1 MiB of RSS, and a 900 MiB heap then fitted.
3. Medium · scale: one token a minute overran slow growers. 58 GiB, seed 8, 6 GiB cc1 over 5 min: killed at 271 s, where
   main holds; 9 of 24 cases.
4. Low: past 256 processes the rest read as memory to come. Low: with nothing live main repeats its last `rss_unsettled`,
   v3's stock gate did not.

Held: 40 seeds with memory spikes, the books balanced; ticket faults and signals mint nothing; 5 s CPU bursts cost no
build; a tick at 4,000 processes 3.5 ms past the scan, main's 1.8.

The real build found one more: a set of builds ended together, nothing was live for a tick, and the token just taken came
back (`heavy-fix3`, five times).

v4 on the same drivers: 1 keeps 16.0 builds in all 14 cases; 2 reads the cache as free; 3 passes the memory in none of
24; the stock gate differs from main's in none of 37,500 fuzzed answers; pass 1's and 2's as before.

### The architect, on v4

Change. The first two, and the third as `UX-2666`:

1. v4 took every process past the `pool + 1` largest as memory to come, and no token frees an element's own `-j`. 16
   builds, one with 32 x 2.5 GiB of its own, 0.5 GiB free: pools 31, 24 and 15 never moved; now 26, 19 and 10, 2.9 GiB
   free. The cost: one 60 GiB job and 1 GiB free goes to 6 builds, where v4 stopped at 13.
2. With reused pids in the fuzz a stock run differed from main in 4,894 of 24,000 steps; now 0.
3. The ticket is spent only when a build ends.

### Pass 4, on v4

Breaker pass on design and code (opus). new Highs: 1.

1. High · identity: remembered RSS against today's budget counts shared pages once per process after they are gone. Real,
   under a 1.7 GiB cap: a 260 MiB parent that forks 8 copy-on-write workers for 3 s of every 8 took 8 builds to 5.0, with
   1,399 MiB free throughout.
2. Medium · ordering: after 60 s of someone else's shortage the pool could not grow back while an element whose one large
   job had ended lived on: a 16 GiB peak, 16 builds to 6.
3. Medium · scale: after a memory-pressure burst the tokens that came back overran slow growers, three of seven cases;
   main none.
4. Low: a `memory.stat` with no `active_file` lost `inactive_file` too.

Held: real cgroups with clean, dirty and mapped cache; tmpfs not counted free; seed 0; a ticket out at stop; and, real
processes under a cap, the pool 8 to 6 by ticket and back in 100 s.

v6 on the same drivers: 1 keeps 8.0 builds in the real run and all nine scripted; 2 is back at 16.0 in each case; 3
passes the memory in none of seven, 8 and 18 jobs as main. Pass 1's 48 cases pass it in the 9 where main does, pass 2's
14 keep every build, pass 3's 14 spikes too and none of its 24 slow growers passes; 0 of 37,500 stock answers differ.

### Pass 5, on v6

Breaker pass on design and code (opus). new Highs: 2.

1. High · ordering: at the default seed, one element compiles, a job ends large, and tokens sit unread; then every element
   compiles. main drains the unread ones on its sum; v6 waited for a short tick, when the jobs held them all. Main passes
   the memory in none of 12 cases, v6 in all: 28 GiB, 2.8 GiB cc1, main 10 jobs, v6 16 and a kill at 213 s.
2. High · ordering: after a pressure burst v6 gave back every token while an element with a known 6 GiB job ran one of
   them; then it ran wide. 58 GiB: main 7 with 16 GiB free, v6 15 and a kill; so in all five cases.
3. Medium · capacity: a live element's ended 45 GiB job on 118 GiB held every return for good, 1.0 build; a 16 GiB one
   with 8 helpers of 100 MiB, 6.0.
4. Low: one shortage can take two tokens, the wait one and the scheduler's spent ticket another.

Held: `stop` during the wait, 31 to 80 ms; tickets off mid-wait; stock fuzz with reused pids; pass 4's real cases.

v7 on the same drivers: 1 passes the memory in none of 12 (least free 0.8 GiB, as main), 2 in none of five; 3 is back at
16.0 builds in all five. Passes 1 to 4's drivers as v6 read, every build kept, but the pool beside a large job stands at 17
or 18 where v6 kept 31: unread tokens main takes too.

### Pass 6, on v7

Breaker pass on `owed` (opus). new Highs: 1.

1. High · ordering: a shortage of 15 s takes 7 to 14 tokens; a large job ends and tokens stand unread, so main falls to its
   width; the owed ones then come back past it, and the wide phase passes the memory: 58 GiB, 6 GiB cc1, main 6 with 25
   GiB free, v7 12 to 15 and a kill. All 12 cases, main none.
2. Medium · ordering: `UX-2664`'s return beside a giant that has not compiled yet, small jobs never settled: 28 GiB, main
   7, v7 14 and a kill. With the small jobs settled main does the same. v10 holds where main holds.
3. Low: a real 60 s shortage costs builds until the owed ones are back: 974 elements in 27 min, main 1,182.

Held: builds in lulls as main, 460 elements against 470; a giant between jobs after a burst; pressure's tokens never owed.

v8 on the same drivers: 1 passes the memory in none of 12, the pool at main's width (7, 8, 17) before the wide phase; pass
5's 17 cases as v7; in lulls 394 to 402 elements against main's 470 to 474 where a shortage came first.

### Pass 7, on v8

Breaker pass on `owed` alone. new Highs: 1.

1. High · ordering: after a shortage demand dips to 8 jobs. A stock pool, wider, has tokens unread and drains; the shrunk one
   has none, so nothing falls and every owed token comes back later. 58 and 28 GiB: main 8 and survives, v8 14 to 15 and a
   kill, three of three each; 118 GiB survives.

Held: 47 random orders of shortage, pressure, dips and wide phases: none failed on v8 alone, 20 on main alone.

v9 and v10 on every driver of passes 5 to 7: no kill in 12 + 12 + 12 + 5 cases. v10 asks for the builds beside a small
growing job too, and holds in pass 6's Medium 2 wherever main does. The cost, against main: after a 60 s
shortage beside a 16 GiB ended job 658 elements where main has 1,182; with no shortage as main; in lulls 465 to 550 against
470 to 474.

### Pass 8, on v9

Breaker pass on the return to the builds that run. new Highs: 1.

1. High · ordering: no shortage needed. The queue runs dry, both pools drain to main's width beside an ended large job;
   then v9 starts as many builds as it has tokens, so one comes back, starts one more, and so on; when each compiles one
   large job, a kill: 58 GiB, 6 GiB cc1, main 7, v9 10. All 6 lull cases, main none.

Held: 38 random orders with demand at the shrunk pool's width, none failed on v9 alone.

v11 on every driver of passes 5 to 8: no kill where main has none: 12, 5, 12, 12 and 6 cases.

### The verifier, on v7

Seven rows held, `UX-2664` in part. Taken: 46 existing tests whose gate stubs lack the attributes v7 read (v11 reads none);
a returned token nobody read was taken back and its count lost (the count is gone); pressure from the first tick, when the
gate is not asked, lost the opening width (now given); five guards that could not fail; four sentences that disagreed with
the code. Stock and `--plan` runs answered as main's over 120 seeds of 400 ticks.

## Required Fix

The gate takes its implicit count: `live` in a stock run, 1 under the patch. The Decision above says the rest.

## Out of Scope

Admission's 0 (`UX-2211`).

## Acceptance Test

The case above holds nothing at pool 7 patched, still holds stock; mutation: `live` under the patch reds it (container).

## Outcome (round 249, 2026-12-22) — 🟢 Done

**Premise:** held. Main sizes 8 jobs as 17; and the count alone was not enough: with it fixed, a withdraw still never came (`UX-2660`).

### The gap and the close, measured

```text
main   A 8 live 1 GiB, 12 GiB, pool 7   rss_over 1x17   over True
v11    A                                 None            over False
turn.py, 6 GiB jobs, 118 GiB            main 373 ticks of 3000 past the memory, v11 67
turn.py, 2.8 GiB jobs, 28 GiB           main 406, v11 88
```

The gate counts `pool + 1` jobs under the patch and answers as main in a stock run (0 of 37,500 fuzzed answers differ).

Real builds, by the testing thread (4 builders, a 13 GB cgroup cap, sixteen elements of a 1 GB and two 2.7 GB jobs, one
run each, `/mnt/project-files/memory-limit-round-249/`):

```text
               pool, this change                                                 wall    without   rss above 9 GB, 0.27 s samples
jobs too big   3, 2 at 15.1 s, 1 at 27.7, 2 at 30.5, 1 at 67.7, 2, 3 at 74.5     96 s    84 s      26, without 97
the same, busy 3, 2 at 11.2 s, 1 at 43.2, 2 at 44.0, 1 at 54.9, 2, 3 at 71.6     79 s    82 s      16, without 92
jobs that fit  3 throughout (v7)                                                 66 s
```

No build failed and no process was killed, with or without; every ledger balanced. The peak is the same, 11.5 to 11.6 GB:
it comes in the first 15 s, before the first withdraw. What falls is the time near the limit, 25 s to 4 to 7. One run
each, so the walls say no more than that the cost is under their spread.

### Mutations verified red and reverted (10)

| # | mutation | reddened |
|---|---|---|
| A | live slots counted under the patch | `test_a_patched_builds_token_is_its_own_slot[True-None]` and 3 more |
| A2 | the added job not counted | `test_an_add_sizes_every_job_at_the_largest` and 2 more |
| P5a | unread ones wait for a short tick | `test_unread_tokens_go_before_the_wide_phase` |
| P5b | a held one goes on the sum | `test_unread_tokens_go_before_the_wide_phase` |
| P5h | unread ones on an unsettled job | `test_unread_tokens_go_before_the_wide_phase` |
| P6c | the reserve left out | `test_unread_tokens_go_before_the_wide_phase` |
| H | stock says withdraw_held | `test_unread_tokens_go_before_the_wide_phase` and 2 more |
| I | mode not passed | `test_a_patched_builds_token_is_its_own_slot[True-None]` and 16 more |
| P | stock over counts an unsettled job | `test_a_stock_gate_reads_as_it_did` |
| Q | stock adds on an unsettled job | `test_a_stock_gate_reads_as_it_did` and 2 more |

### Deviation from the Required Fix

Wider than filed: the count is one of the eight parts of one Decision, and the guard is a new file.
