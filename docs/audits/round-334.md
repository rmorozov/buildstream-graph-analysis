# Round 334 - tell the truth about the job pool

Run on 2026-12-26 on `claude/project-thread-ifxjmy`, base main `13addcc87`. Ruslan chose all four threads of the evening's batch; this one starts from what the report of a real build said
about the pool, and it was wrong.

```text
closed        UX-3940 (filed here, High); UX-3742, UX-3923 (Medium); UX-3941, UX-3942 (filed here, Medium)
read          UX-3761: the first idle slot time by cause; the row stays open
filed, open   UX-3943 (Medium)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was read

Four freedesktop-sdk captures of the day, 4 vCPU, `jobserver=auto`. All 25 sandboxes of each joined the pool. The report said "outside the pool" of 11 elements, because every element has the
same `build-root` and the row goes by it. It now names each row by its sandbox: none is outside, in all four.

## Who held the slots

The first design read the slots out of the trace and a breaker refuted it: a trace shows jobs, not tokens, and has no clock for a wait. So make and ninja count both themselves, in the library `bga` already loads
into them. On real builds with make 4.2.1, 4.3, 4.4.1 and ninja 1.13 their sums agree with what the pool lacked to within 0.5 token-seconds.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | - | UX-3940 | no High; five Mediums and three Lows, each reproduced; all repaired | 122k | 18 | 32 m | $1.25 |
| breaker | opus-5-6 | - | UX-3742 | the first design refuted, reading the trace for who held a slot; make and ninja count it themselves instead | 113k | 28 | 14.8 m | $1.45 |
| breaker | opus-5-6 | - | UX-3742 | first pass 2 High, 6 Medium, 1 Low; on the repairs 0 High, 2 Medium; all fixed | 395k | 66 | 74.2 m | $4.15 |
| verifier | sonnet-5-6 | - | UX-3742, UX-3923, UX-3941, UX-3942 | figures and behaviour hold; 4 repository checks red and 3 sentences wrong; all fixed | 1251k | 149 | 90.6 m | $5.35 |
| breaker | opus-5-6 | - | UX-3742 | on the head joined with round 335 one Low, on the reader after Codex 3 Mediums and 4 Lows; one Low left | 446k | 54 | 79.6 m | $4.17 |
| session | opus-5-6 | - | UX-3742, UX-3923, UX-3941, UX-3942 | four Mediums closed, two of them filed here | 1529k | 380 | 591 m | $31.27 |
| session | opus-5-6 | - | UX-3940 | one High closed | 502k | 75 | 25.6 m | $7.52 |

## Checks

The 86 test files that name the job pool or the vCPU readers: 2,864 passed, 9 skipped; the two that failed (a missing `bwrap` on the host, a field not yet declared for the bundle) pass since.

The second part: the 467 files that name what changed, 13,924 passed, 58 skipped, 10 failed: 7 are the container's (a private scratch directory, `hidepid` mounts; the 4 of `hidepid` fail on the base too), 3 pass since. On the head joined with PR 575 the push gate read 5,601 passed, 3 skipped.
