# Round 326 - the Highs that waited for a reading

Run on 2026-12-26 on `claude/project-thread-6mpafy`, base main `e9256cf33`. Ruslan asked to clean up the backlog before new feedback from his project, and chose
this lane with three others: finish the Highs whose code was in and whose reading was not. The session worked alone until `UX-2042`, which two breaker runs and a verifier read.

```text
closed        UX-1361 (the weekly capture), UX-1437 (the fold's facts), UX-1438 (the report row's parts), UX-1858 (the gate's win), UX-3780
filed         UX-3780 (closed here), UX-3781, UX-3782, UX-3783; UX-3784..UX-3799 unused
then          UX-2042, in its own pull request: it changes what a capture without the gate holds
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
- **The second reader of make's flags is gone (`UX-2042`)**, and what is left had to be coarse. Each attempt to read a `MAKEFLAGS` word as make does missed a spelling; two attacks,
  a review and random values against real makes moved the check from "which width is this" to "could this be one". The random run is a guard now; 2,250 values found no miss.

## Checks

- **`UX-1437` closed on an amended Acceptance**: its 6 s bar is withdrawn. The shared facts cost nothing and save nothing that rises above the spread.
- **Not measured**: a real `bst` under `UX-1438`'s snapshot (a stub handed over the log).

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-2042 | four Highs closed, the report's log read sped up in part, the make wrapper's rewriting deleted, three rows filed | 834k | 269 | 201.9 m | $17.72 |
| breaker | opus-5-6 | high | UX-2042 | passes 1 and 2: two Highs, then none | 302k | 33 | 25.5 m | $2.99 |
| verifier | opus-5-6 | high | UX-2042 | held on one High | 123k | 53 | 25.3 m | $1.64 |
| breaker | opus-5-6 | high | UX-2042 | pass 3: no High, two Mediums | 85k | 26 | 13.9 m | $1.25 |
