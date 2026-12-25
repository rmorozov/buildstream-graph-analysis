# Round 316 - a real scheduler runs the farm's compiles

Run on 2026-12-25 on `claude/project-thread-65p2b3`, base main `5ad1adbdd`. Stage four of the recc design (rounds 287, 293, 297, 308), its container half:
no code of bga changed.

```text
in progress   UX-3275 (the farm route has only met a stand-in): the container arms are read, the two-host arm is the owner's
filed         UX-3391 (a farm that takes compiles and runs none holds the build unsaid); UX-3392..UX-3409 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What it says

BuildGrid 0.9.9 and a buildbox-worker of 1.4.32 take the compiles that `--jobserver-farm` sends, and every finished build's books balanced: 30 builds of
33, the other three being the farm with no worker, ended by ctrl-C ([lines](data/round-316-grid/grid.txt)). On one host of 4 vCPUs, three repeats:

```text
arm                                     wall, s        what it shows
no farm                                 52
24 farm tokens                          70-75          28 reccs at once, 3 compilers here; the farm's own compilers share these cores
the farm runs 2 at once                 312-316        N above what the farm gives is slower than no farm
one of two workers lost                 101            674 with BuildGrid's default wait of 600 s
no worker                               no end         362 with a queue limit of 20 s in BuildGrid: all compiled here
```

The worker must be of buildbox 1.4.12 or newer: 1.4.7, the version recc is pinned at, ends at its first compile. The guide says what the farm's
configuration needs.

## Checks

- **Not measured**: a farm on another machine, a speed-up, a network, and whole elements on this farm (the rig's own configuration failed them).

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | unknown | UX-3275 | 33 builds against a real BuildGrid; the two-host half stays open | 372k | 63 | 137 m | $5.96 |
