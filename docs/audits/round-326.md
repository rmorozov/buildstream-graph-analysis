# Round 326 - the Highs that waited for a reading

Run on 2026-12-26 on `claude/project-thread-6mpafy`, base main `e9256cf33`. Ruslan asked to clean up the backlog before new feedback from his project, and chose
this lane with three others: finish the Highs whose code was in and whose reading was not. The session worked alone.

```text
closed        UX-1361 (the weekly capture), UX-1437 (the fold's facts), UX-1438 (the report row's parts), UX-1858 (the gate's win), UX-3780
filed         UX-3780 (closed here), UX-3781, UX-3782, UX-3783; UX-3784..UX-3799 unused
next          UX-2042, in its own pull request: it changes what a capture without the gate holds
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What the readings said

- **The gate wins where a makefile forces its width, and has nothing to win on freedesktop-sdk.** On 4 vCPU the forced elements go from 8 jobs at once to 2, on 3 of 3 repeats,
  and the busy cores at p95 from 4.00 to about 2.2. In the freedesktop-sdk slice no make minted a pool of its own, gate on or off.

- **The report has slowed since round 178.** At 2M processes, on one host, its merge reads 61.6 / 69.1 s and main 98.6 / 110.3 s, and the memory went
  from 648 to 1,846 MB. No one commit did it. `UX-3780` takes back about a third of the parse's loss, too little to show in the row's wall. `UX-3782` is the rest, and
  asks for a budget, because nothing watched either figure.
- **With `--jobserver` a second pass over the log had no name**: 65% of the row was named, now 96.7%. The pass itself is `UX-3781`.
- **The capture is steady**: five green scheduled runs, where three were asked.

## Checks

- **`UX-1437` closed on an amended Acceptance**: its 6 s bar is withdrawn. The shared facts cost nothing and save nothing that rises above the spread.
- **Not measured**: a real `bst` under `UX-1438`'s snapshot (a stub handed over the log).

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-1858 | four Highs closed on their readings, three rows filed | 567k | 149 | 65.1 m | $10.53 |
