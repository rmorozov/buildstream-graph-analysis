# Round 273 - the pool's memory limit after a lull (lane M)

Run on 2026-12-23 on `claude/project-thread-tv3xdf`, base main `fa46ef014`. Ruslan queued lane M behind PR 474, asked for an advisor
during it, and proposed the fourth route.

```text
closed        UX-2667, on the owner's fifth route, a constant for a slot (after PR 488, which only measured)
filed         UX-3040 (Medium: the report does not say memory kept the pool narrow), UX-3041 (Medium: advice on a slot's memory),
              UX-3042 (Low: a profile that loads by itself)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

No design was built. Four routes were tried in the model, on the real controller, and each is killed where main finishes:

```text
route                               restores the width             killed where main lives
a rule on this build's past         -                              2 to 3 tokens past main's pool
the plan's job sizes                yes, 1043 elements for 471     when the plan is of another commit
suspending jobs as they grow        yes, pool 15 for 7             when a job outgrows a tick, 16 GiB in 1 s
a check as a job starts, by         yes, 31 jobs for 5             when a command is first large after a lull
command (Ruslan's, `make -l`)
```

The fourth also survives a kill main has, giants of a known command with no lull before them. Its design went to Codex and was sent back: a large command that
grows past its largest is enough to kill it (7 GiB after 6), and no bookkeeping repairs that.

The one change is a test: a lull after one large job leaves the pool no wider than every slot may need. Round 261's
refuted route passed the gate's 236 tests and fails it in three of four cases. The figures are in `UX-2667`.

Then the owner proposed a constant memory size for a slot, and all three layers: that constant, advice from recorded builds, a profile
by itself. The first is built. Two breaker passes and one of the architect's: `UX-2667`'s "the slot cap".

## Runs

Every model figure in `UX-2667`, run again on `5dd78d153` with `TREE` and `PYTHONPATH` at the checkout and `TMPD` at an empty directory. The
drivers are under `memory-gate-round-273/` on the project drive; the `f6.py` and `codex.py` ones under its `design/model/`. Lines no
figure uses are left out here; the whole output is `runs-5dd78d153.txt` beside the drivers. Cases 3 to 5 of the design's table were reasoned, not run.

```text
$ python3 -c "from b_builds import *; g(16,0,1,1); g(16,0,1,0)"
/home/user/pr488 16 GiB peak, shortage  0 s, makes +1, lulls, seed 0: builds mean  6.4, outside lulls  6.0, last 5 min  5.5; pool end 5 owed -; done 471
/home/user/pr488 16 GiB peak, shortage  0 s, makes +1, no lull, seed 0: builds mean 16.0, outside lulls 16.0, last 5 min 16.0; pool end 18 owed -; done 1182
$ python3 m1_margin.py 0
58/16 6 GiB, pool kept main: survives, least free 16.2; (pool, owed) at each phase's end [(15, '-'), (7, '-'), (7, '-'), (7, '-')]
58/16 6 GiB, pool kept 8: survives, least free 10.2; (pool, owed) at each phase's end [(15, '-'), (8, '-'), (8, '-'), (8, '-')]
58/16 6 GiB, pool kept 9: survives, least free 4.2; (pool, owed) at each phase's end [(15, '-'), (9, '-'), (9, '-'), (9, '-')]
58/16 6 GiB, pool kept 10: OOM at 428 s, 10 large jobs, pool 10; pool at each phase's end [(15, '-'), (10, '-'), (10, '-')]
$ python3 m1_margin.py 1
28/16 3.2 GiB, pool kept main: survives, least free 8.9; (pool, owed) at each phase's end [(15, '-'), (6, '-'), (6, '-'), (6, '-')]
28/16 3.2 GiB, pool kept 7: survives, least free 5.7; (pool, owed) at each phase's end [(15, '-'), (7, '-'), (7, '-'), (7, '-')]
28/16 3.2 GiB, pool kept 8: survives, least free 2.5; (pool, owed) at each phase's end [(15, '-'), (8, '-'), (8, '-'), (8, '-')]
28/16 3.2 GiB, pool kept 9: OOM at 428 s, 9 large jobs, pool 9; pool at each phase's end [(15, '-'), (9, '-'), (9, '-')]
$ python3 m1_margin.py 2
118/32 6 GiB, pool kept main: survives, least free 16.4; (pool, owed) at each phase's end [(31, '-'), (17, '-'), (17, '-'), (17, '-')]
118/32 6 GiB, pool kept 18: survives, least free 10.4; (pool, owed) at each phase's end [(31, '-'), (18, '-'), (18, '-'), (18, '-')]
118/32 6 GiB, pool kept 19: survives, least free 4.5; (pool, owed) at each phase's end [(31, '-'), (19, '-'), (19, '-'), (19, '-')]
118/32 6 GiB, pool kept 20: OOM at 429 s, 20 large jobs, pool 20; pool at each phase's end [(31, '-'), (20, '-'), (20, '-')]
$ python3 m1_margin.py 3
118/32 16 GiB, pool kept main: survives, least free 38.3; (pool, owed) at each phase's end [(31, '-'), (11, '-'), (5, '-'), (5, '-')]
118/32 16 GiB, pool kept 6: survives, least free 22.4; (pool, owed) at each phase's end [(31, '-'), (11, '-'), (6, '-'), (6, '-')]
118/32 16 GiB, pool kept 7: survives, least free 6.5; (pool, owed) at each phase's end [(31, '-'), (11, '-'), (7, '-'), (7, '-')]
118/32 16 GiB, pool kept 8: OOM at 426 s, 8 large jobs, pool 8; pool at each phase's end [(31, '-'), (11, '-'), (8, '-')]
$ python3 m4_newcomers.py 0 8 9
kept None /home/user/pr488 58/16, 16 builders, 6 GiB, 16 go large, 10 min gap: survives, least free 10.0; (pool, builds) [(15, 16), (7, 8)]
kept 8 /home/user/pr488 58/16, 16 builders, 6 GiB, 16 go large, 10 min gap: survives, least free 4.0; (pool, builds) [(15, 16), (8, 9)]
kept 9 /home/user/pr488 58/16, 16 builders, 6 GiB, 16 go large, 10 min gap: OOM at 833 s, 10 large jobs, pool 9; (pool, builds) [(15, 16), (9, 10)]
$ python3 m4_newcomers.py 1 18 19
kept None /home/user/pr488 118/32, 32 builders, 6 GiB, 32 go large, 10 min gap: survives, least free 10.0; (pool, builds) [(31, 32), (17, 18)]
kept 18 /home/user/pr488 118/32, 32 builders, 6 GiB, 32 go large, 10 min gap: survives, least free 4.0; (pool, builds) [(31, 32), (18, 19)]
kept 19 /home/user/pr488 118/32, 32 builders, 6 GiB, 32 go large, 10 min gap: OOM at 834 s, 20 large jobs, pool 19; (pool, builds) [(31, 32), (19, 20)]
$ python3 m4_newcomers.py 2 6 7
kept None /home/user/pr488 118/32, 32 builders, 16 GiB, 32 go large, 10 min gap: survives, least free 22.0; (pool, builds) [(31, 32), (5, 6)]
kept 6 /home/user/pr488 118/32, 32 builders, 16 GiB, 32 go large, 10 min gap: survives, least free 6.0; (pool, builds) [(31, 32), (6, 7)]
kept 7 /home/user/pr488 118/32, 32 builders, 16 GiB, 32 go large, 10 min gap: OOM at 830 s, 8 large jobs, pool 7; (pool, builds) [(31, 32), (7, 8)]
$ python3 k3_builds.py
/home/user/pr488 58/16, 16 builders, 6 GiB, 16 go large, no gap (twin): OOM at 211 s, 16 large jobs, pool 15; (pool, builds) [(15, 16), (15, 16)]
$ python3 m2_plan.py
58/16 6 GiB, then giants; main: survives, least free 17.0; (pool, owed) at each phase's end [(15, '-'), (7, '-'), (7, '-'), (7, '-')]
58/16 6 GiB, then small jobs; main: survives, least free 51.4; (pool, owed) at each phase's end [(15, '-'), (7, '-'), (7, '-'), (7, '-')]
58/16 6 GiB, then giants; plan is right: many giants: survives, least free 17.0; (pool, owed) at each phase's end [(15, '-'), (7, '-'), (7, '-'), (7, '-')]
58/16 6 GiB, then small jobs; plan is right: one giant: survives, least free 51.4; (pool, owed) at each phase's end [(15, '-'), (15, '-'), (15, '-'), (15, '-')]
58/16 6 GiB, then giants; plan is stale: it holds one giant: OOM at 409 s, 15 large jobs, pool 15; pool at each phase's end [(15, '-'), (15, '-'), (15, '-')]
$ python3 m3_builds.py 1
/home/user/pr488 16 GiB peak, shortage  0 s, makes +1, lulls, seed 0: builds mean 14.2, outside lulls 16.0, last 5 min 14.5; pool end 31 owed -; done 1043
$ python3 f1.py 0
58/16 6 GiB grow 60s lag 1, then wide; main: survives, least free 16.2; pools [15, 7, 7, 7]; giants done in last phase 63, most frozen 0
58/16 6 GiB grow 60s lag 1, then wide; no unread drain: OOM (giants done 0) at 408 s, 15 large jobs, pool 15; pool at each phase's end [(15, '-'), (15, '-'), (15, '-')]
58/16 6 GiB grow 60s lag 1, then wide; no unread drain + freezer: survives, least free 6.6; pools [15, 15, 15, 15]; giants done in last phase 80, most frozen 8
$ python3 f2.py 3 4 0 1
118/32 16 GiB (then None) grow 1.0s lag 1 ticks reserve 3.0: freezer: OOM (giants done 0) at 370 s, 31 large jobs, pool 31
$ python3 f2.py 0 8 0 4
58/16 6 GiB (then None) grow 2.0s lag 4 ticks reserve 3.0: freezer: OOM (giants done 0) at 372 s, 15 large jobs, pool 15
$ python3 s1.py 1 240
118/32 16GiB in 60s lull    then small cc | main                : survives, least free 102.1; mean jobs in last phase 5.0, giants done 0
118/32 16GiB in 60s lull    then small cc | free memory only    : survives, least free 102.1; mean jobs in last phase 31.0, giants done 0
118/32 16GiB in 60s lull    then small cc | + claims            : survives, least free 102.1; mean jobs in last phase 7.0, giants done 0
118/32 16GiB in 60s lull    then small cc | + claims by command : survives, least free 102.1; mean jobs in last phase 31.0, giants done 0
118/32 16GiB in 60s lull    then wide ld  | main                : survives, least free 38.3; mean jobs in last phase 5.0, giants done 20
118/32 16GiB in 60s lull    then wide ld  | free memory only    : OOM (giants done 0) at 384 s, 31
118/32 16GiB in 60s lull    then wide ld  | + claims            : survives, least free 6.5; mean jobs in last phase 7.0, giants done 28
118/32 16GiB in 60s lull    then wide ld  | + claims by command : survives, least free 6.5; mean jobs in last phase 7.0, giants done 28
118/32 16GiB in 60s lull    then wide cc  | main                : survives, least free 38.3; mean jobs in last phase 5.0, giants done 20
118/32 16GiB in 60s lull    then wide cc  | free memory only    : OOM (giants done 0) at 384 s, 31
118/32 16GiB in 60s lull    then wide cc  | + claims            : survives, least free 6.5; mean jobs in last phase 7.0, giants done 28
118/32 16GiB in 60s lull    then wide cc  | + claims by command : OOM (giants done 0) at 384 s, 31
118/32 16GiB in 60s no lull then small cc | main                : survives, least free 95.9; mean jobs in last phase 31.1, giants done 1
118/32 16GiB in 60s no lull then small cc | free memory only    : survives, least free 95.9; mean jobs in last phase 31.1, giants done 1
118/32 16GiB in 60s no lull then small cc | + claims            : survives, least free 100.7; mean jobs in last phase 7.0, giants done 1
118/32 16GiB in 60s no lull then small cc | + claims by command : survives, least free 95.9; mean jobs in last phase 31.1, giants done 1
118/32 16GiB in 60s no lull then wide ld  | main                : OOM (giants done 0) at 118 s, 31
118/32 16GiB in 60s no lull then wide ld  | free memory only    : OOM (giants done 0) at 118 s, 31
118/32 16GiB in 60s no lull then wide ld  | + claims            : survives, least free 12.0; mean jobs in last phase 7.0, giants done 29
118/32 16GiB in 60s no lull then wide ld  | + claims by command : survives, least free 11.9; mean jobs in last phase 7.0, giants done 29
118/32 16GiB in 60s no lull then wide cc  | main                : OOM (giants done 0) at 118 s, 31
118/32 16GiB in 60s no lull then wide cc  | free memory only    : OOM (giants done 0) at 118 s, 31
118/32 16GiB in 60s no lull then wide cc  | + claims            : survives, least free 12.0; mean jobs in last phase 7.0, giants done 29
118/32 16GiB in 60s no lull then wide cc  | + claims by command : OOM (giants done 0) at 118 s, 31
$ python3 f6.py
F6: 58/16, known 6 GiB, next 7 main survives, least free 10.2; pools [15, 7, 7, 7]; mean jobs in last phase 7.0, giants done 14, most frozen 0
F6: 58/16, known 6 GiB, next 7 design OOM (giants done 0) at 426 s, 9 large jobs, pool 9; pool at each phase's end [(15, '-'), (15, '-'), (15, '-')]
$ python3 codex.py
F1 v1 OOM at 58 s, 31 running, 118.5 GiB
F1 v2 fits, 30 running, 106.5 GiB
F2 v1 OOM at 64 s, 7 running, 118.3 GiB
F2 v2 fits, 6 running, 108.0 GiB
```

## Mutations

Round 261's patch, 3 of 4 cases red; an unread token never drained, 4; each large job counted once, 4; two more jobs in reserve, 4.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| advisor | fable-5-2 | unknown | UX-2667 | leave it and document; named a third route, suspending growth, and what kills it | 104k | 10 | 6.6 m | $1.94 |
| breaker | opus-5-6 | high | UX-2667 | two passes: four new Highs, two Mediums, a Low; three fixed, the rest are the bar the owner moved | 289k | 40 | 80.4 m | $2.78 |
| architect | opus-5-6 | high | UX-2667 | keep the cap, its limit written; three more kills of the known kind and the narrowest invariant | 172k | 16 | 14.3 m | $1.37 |
