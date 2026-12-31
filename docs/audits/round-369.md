# Round 369 - three clock tests that a busy runner turned red

Run on 2026-12-30 on `claude/project-thread-6rvlb8`, base main `bbe9cab21`. The merge steward asked for it: three tests that read their own clock were red that day in changes that did not touch what they test. Only tests change, and one CI script.

```text
closed        UX-4600, UX-4601, UX-4602, UX-4603 (filed here, Medium)
unused        UX-4604
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was found

Each had its own cause, and none was a limit set too low. No limit is raised.

```text
test                        the red                        what the clock also read             now
the hook's window walk      an open of 100.9 and 103.2 ms  a write waiting for the disk         its log is in memory
the relay that is silent    1.114 s against 1.1            what a start costs on that runner    judged by a start beside it with no wait
the layout saving           -1.5 ms against 4.5            a load on one of its two halves      the two states timed in turn, the fastest of each
```

One more came from this round's own pull request: a CI install step whose second and third tries failed 25 ms after a slow first one, on a lock its dpkg still held. A try now waits for it (`UX-4603`, a pull request of its own).

## Checks

- **8 of 8 mutations red**, in the tasks' Outcomes.
- **The disk's red was reproduced**: on a stalled disk main's walk failed 4 of 14 runs, each at a memory's first open as in CI, and the new one 0 of 14.
- **The other two were replayed**, by adding the load's shape to the reading: main's layout probe reads 0.7 ms saved under it and the new one 23.4.
- A gate that waits 120 ms past its deadline is red, and so is a hook that waits 150 ms.
- **Not reproduced:** CI's own loads for the relay and the page. 24 busy loops on 4 processors did not reach the relay's.
- The outside review found no command beside the readings. The scripts are in `docs/audits/data/round-369/`, and the tasks give their output.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-4600 to UX-4602 | three rows filed and closed | 202k | 41 | 16.8 m | $3.12 |
