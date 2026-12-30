# Round 356 - A review comment that is true and says why

Run on 2026-12-30 on `claude/project-thread-8sshsb`, measured against main `9f097c90c` and joined with 0.11.0. The first lane of the batch after 0.11.0. It changes what a reviewer reads, so its merge waits for the owner, and for the release.

```text
closed        UX-4301, UX-4280 (Medium); filed and closed UX-4380, UX-4381 (High)
filed, open   none; UX-4382 to UX-4399 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The contradiction

Rounds 351 and 352 made the verdict right: 0 of 60 normal reviews fail. The comment around it had been written for a pair of like builds, and a review's baseline is seldom one. The verdict moved from the pair to the history, and the text stayed with the pair.
It is a right diagnosis on another patient's chart. So each sentence now rests on what the verdict rests on, or is left out.

## The reading

Each judged build of rounds 344, 348 and 352 by the kit's own command (`docs/audits/data/round-356/comments.py`), on main and on this branch:

| what the comment does | before | now |
|---|---|---|
| lists as moved what the baseline had only not built | 44 of 47 normal reviews | 0 |
| says that there is no Plane 2 capture, though it judged by one | 42 of 47 | 0 |
| names an element by the clock with nothing slowed (`UX-4301`) | 10 of 47 | 0 |
| names one that waited or lost its `-j` | 8 of 8 reviews | 8 of 8 |
| says which program used the added CPU time, and it is the planted one | never | 27 of 27 elements |

Exit codes, ratios and gates are the same in all 110 builds.

## What decided `UX-4301`

The filing asked for a limit on queueing, and the two kinds lie at 0.83 and 0.91 seconds of queue per CPU second, too near for one. The queue was the wrong figure to put a limit on: 100 s of it over four processes is 25 s of the clock.
Taken off as such, the slower elements of normal builds fall to x1.17 or less and those that waited stay at x1.85 or more, and the limit is the x1.75 that was there.

## What stays open

- **All 27 elements were slowed by one planted program.** How a real slowdown is spread over programs is not known; the comment says so where three do not hold half of it.
- **All builds are of freedesktop-sdk.** A second project is the pilot's.
- **An element that went from under 2 s to much more** is in none of these builds, so `UX-4280` is read on its case alone.

## Checks

- **37 mutations red**, one of them after its test was made sharper.
- **Codex on PR 608**, at `fe0983e4bf`: one finding, a queue read from a few of an element's processes was taken as its whole queue. Fixed in `UX-4301`; no comment on the stored builds changes, and the queue of all 3,281 of their elements stays known, at up to 44% of an element's processes unmeasured. At `0055c3700d`: one more, a wait claimed for an element that also used more CPU time than usual. Fixed there too.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-4280, UX-4301, UX-4380, UX-4381 | four closed, two of them filed here | 303k | 46 | 24 m | $4.84 |
