# Round 381 - a slowdown of round 380, and the daily timing job

Run on 2027-01-01 on `claude/project-thread-vb9zxz`, base main `fbcb7fc47`. The merge steward read the daily timing run after round 380 was merged and found both.

```text
closed        UX-4671 (filed here, High), UX-4672 (filed here, Medium)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was found

Round 380 made a build wait for what its dependencies need to run, with an edge for each. On a made-up run of 4,000 elements that was four times the edges, and `bga analyze` took 14 s in place of 9. Most of them repeat what another edge implies. Those are gone, and the time is what it was. The real captures have 389 elements at most and showed no difference either way.

The timing job was red for another reason: it ran the suite without the cgroup that 75 of the lab's tests need.

## Checks

- **3 of 3 mutations red**, in the tasks' Outcomes.
- **The report is the same to the byte** on 16 real captures, and 75 sets of dropped edges are priced the same; the captures, the seed and the sums are in `UX-4671`'s Outcome.
- **Not shown:** the timing job itself. It runs daily.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-4671, UX-4672 | two rows filed and closed | 456k | 89 | 187 m | $8.22 |

The figures are the session's at the close less round 380's row, as one session did both; most of the wall is the wait for round 380's merge.
