# Round 355 - shorter checks

Run on 2026-12-29 on `claude/project-thread-z8cpei`, base main `79eccb311`. The bookkeeping lane of a batch of five that the owner chose.

```text
closed        UX-4200 (Medium), UX-2696 (Low), UX-4360 (Medium, filed here)
unused        UX-4361 to UX-4379
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What is new

- **The push gate runs first what guards the changed files.** Ten files that reddened pull requests again and again come first, then the tests whose changed path few other tests name.
  Replayed on 66 red pull request runs, it sees 24 of them whole before the push instead of 13 ([`UX-4200`](../backlog/scenarios/UX-4200-the-push-gate-leaves-out-the-guards-of-what-the-diff-writes.md)).
- **The real-build examples run on two runners** ([`UX-2696`](../backlog/scenarios/UX-2696-bst-examples-is-the-pull-requests-longest-job.md)).
- **The suite of a pull request runs in six shares instead of four** ([`UX-4360`](../backlog/scenarios/UX-4360-the-suite-is-the-pull-requests-longest-job.md)): it had become the longest job.

## What was found

**Most repeated CI runs come from tests that no changed file names.** 57 of the 117 failing files of those 66 runs are such, and three of them cost a hundredth to thirteen seconds and reddened 10 to 16 branches each: the tests of the round's own ledger, of its prices and of the review log.

**The runner limit is the next bound.** The first run of this round took 18.0 min where its jobs need 13.4: three pull requests shared 20 runners. Shorter jobs help most when few pull requests are open.

## Checks

- **15 mutations red**; one was green at first and its cell was added.
- `make push-check`: 6,529 passed in 5 min. CI on `ce081c552`: green.
- **The outside review** of `e76a46282` found one: the figures of `UX-4200` came with neither their command nor their runs. Both are now in [`data/round-355`](data/round-355/replay.py), and the replay calls the shipped function itself.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-4200, UX-2696, UX-4360 | one row filed, three closed | 284k | 77 | 63.3 m | $5.68 |
