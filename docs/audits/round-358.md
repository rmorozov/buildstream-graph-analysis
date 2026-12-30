# Round 358 - predictions beside real builds

Run on 2026-12-30 on `claude/project-thread-qrqg39`, base main `9f097c90c`. The third lane of the batch the owner chose that morning.

```text
closed        UX-2282 (Medium), UX-4420 (Medium, filed here)
in progress   UX-1405 (High): the builds with 1 and with 4 builders are running
unused        UX-4421 to UX-4439
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was found

**`bga blast` names what BuildStream rebuilds.** For 69 of 73 real commits of freedesktop-sdk the two sets are the same, from 4 elements to 131. The other four have a cause each, all on the page:
[`cases/what-a-change-rebuilds.md`](../cases/what-a-change-rebuilds.md).

**The one element named too many was built.** An earlier check of 71 reviews found `components/cryptsetup.bst` in the prediction and not in the build, twice. The job's log has BuildStream building it, both times.
It has the same cache key as a second `filter` element that builds in the same second, and the log reader kept one task for each key. So the prediction was right and the measurement was wrong (`UX-4420`). 4 of 151 stored captures miss that element.
BuildStream's own count of built elements stood in the same capture and disagreed: 58 against 57.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-2282, UX-4420 | one row filed, two closed; the figures come with the round's end | unmetered | unmetered | unmetered | unmetered |
