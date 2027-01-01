# Round 382 - a saved page analysed the build twice

Run on 2027-01-01 on `claude/project-thread-vb9zxz`, base main `e69333d4c`. The merge steward read the timing run that followed round 381 and found it.

```text
closed        UX-4673 (filed here, High)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was found

Round 379's new pages ran the whole analysis again to learn when each element ran. On a made-up run of 4,000 elements the export took 17 s in place of 9. It takes 10 s now.

## Checks

- **2 of 2 mutations red**, in the task's Outcome.
- **The saved pages of 23 captures are the same**, with the sums and the commands in `UX-4673`.
- **Not shown:** the timing job itself. It runs daily.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-4673 | one row filed and closed | 162k | 78 | 101 m | $3.40 |

The figures are the session's at the close less the rows of rounds 380 and 381, as one session did all three; most of the wall is the wait for the timing run.
