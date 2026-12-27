# Round 339 - what a release costs to build

Run on 2026-12-27 on `claude/project-thread-j7g27r`, base main `0d14e8ad7`. Ruslan chose this lane in the batch of 2026-12-27: the command that round 337 designed.

```text
closed        UX-4008
filed         UX-4040 (Medium), from one red of CI on this PR; UX-4041 to UX-4059 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What is new

`bga release-trend` reads a store or a tree of bundles, puts the last ten finished builds of each declared release in one row, and names the elements that made a release dearer or cheaper than the one before. The rest
is one figure, so the rows add up to the difference. The answer on the design's store is in [`UX-4008`](../backlog/scenarios/UX-4008-no-command-compares-two-releases.md), the scripts in
[`data/round-339`](data/round-339).

## What changed on the way

- **The design's noise rule named too much.** By the earlier release alone, three nights a side call 81 of 500 unchanged elements moved; by both, 22. The answer says so where a side has fewer than five builds.
- **What counts as a build is one rule** with the slowdown gate (`UX-4000`, round 338): `bga/counted.py`, written there and read here.

## Checks

- **30 mutations red**, the changed tests on Python 3.13 and 3.14, 3,012 captures in 1.6 s.
- **Codex** on PR 578: three P2, all repaired: an unreadable trace, and one that lost an element, read as a cheaper release, and a capture with its context's old name stopped the command.
- **Not read**: real nights of two declared releases. No store has them yet; the elements are a real build's and the releases are planted.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-4008 | one row closed | 423k | 78 | 18.7 m | $6.42 |
