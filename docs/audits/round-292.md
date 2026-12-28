# Round 292 - the pool is sized from the project's own earlier snapshots (lane M)

Run on 2026-12-23 and 24 on `claude/project-thread-tv3xdf`, base main `2a94aa009`. Ruslan asked for this third layer of the pool's memory limit,
switched on by a flag and off by default. Round 273 built the first, a constant for a slot; round 288 the second, advice from a recorded build.

```text
closed        UX-3042, `bga snapshot --jobserver-fit`
filed         nothing
left          UX-3040, the report on a pool memory kept narrow; UX-3043, a small command recorded at its parent's peak
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What a reader sees

With the flag, and `--bst-patch jobserver`, a snapshot reads the earlier snapshots of the same command and lowers the pool's ceiling to
the number of their jobs that fit in the memory free now. One line on stderr says what it read and what it gave. Without the flag nothing changes.

```text
118 random modelled builds in which the advice applies   killed   time to the default's, where that finishes
the default                                              26       1
--jobserver-fit                                          0        median 1.36, mean 1.55
one element with four times its large jobs: the default  42
--jobserver-fit                                          9        none of them where the default lives
```

These are figures of the real `PoolController` on a scripted host. No wide real host has run it.

## Checks

The first form also set the size of a slot and had the gate watch for a build that outgrows its history. It was built, then dropped: one of
the 118 builds differed, by 2%. Two breaker passes: three Highs on the first (page cache read as used memory, damaged files, a job larger than
all the memory), all fixed, and none on the second. 63 mutations, all red. The passes are in `UX-3042`'s `## Attacks`.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-3042 | two passes: three new Highs on the first form, none on the fixes | 436k | 59 | 28.2 m | $4.27 |
| session | opus-5-6 | unknown | UX-3042 | closed and moved onto the merged layers; its build is in round 288's session row | 252k | 119 | 94.0 m | $7.18 |
