# Round 349 - reading a pilot's weeks

Run on 2026-12-29 on `claude/project-thread-b8nsys`, base main `889c09d18`. The owner chose the four lanes of that day's batch; this is the third.

```text
closed        UX-4240 (Medium, filed here); UX-4241 to UX-4259 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What is new

`bga pilot-results` reads the `builds.tsv` and `verdicts.tsv` that the pilot kit keeps, from its folder or from any number of downloaded artifacts. For each class of build it says how many were judged and by what,
how many would have failed the job, the overhead against uncaptured builds, and whether the class has the history to enforce. The answer on the rehearsal's 78 builds is in
[`UX-4240`](../backlog/scenarios/UX-4240-the-pilots-files-are-counted-by-hand.md).

It reads the files of the 0.10.0 kit and of the kit after `UX-4143`, so a running pilot changes nothing.

## What was found

**A pilot on reviews does not measure a few percent of overhead by itself.** Captured and uncaptured builds are different changes, from 4 to 93 elements in the rehearsal, and 38 of each leave a range of 23% less to 63% longer.
The command prints that range and the guide says how to get the figure: one commit, built twice.

## Checks

- **32 mutations red**; one was green at first and its cell was added.
- **The outside review** of `2192c9341` found one, fixed: a verdict with no build line was taken for a finished build (`UX-4240`).
- **Not read**: the files of a pilot of weeks. None has run yet.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-4240 | one row filed and closed | 251k | 40 | 10 m | $3.63 |
