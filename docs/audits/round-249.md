# Round 249 - the patched memory gate: its sums, its ticket and what it gives back

Run on 2026-12-22 on `claude/project-thread-4agggf`, base main `b3d24cb11`. Ruslan asked for `UX-2610` and more like it
(15:49Z) before he builds a project of thousands of elements on 124 GB and 32 threads, once without the jobserver and once
with `--jobserver auto --bst-patch jobserver`.

```text
closed        UX-2610 (one job a token, not one more per build), UX-2660 (a ticket when no token is unread), UX-2661 (a job
              not finished counts at its size now), UX-2662 (each job at its own size), UX-2663 (a reused pid), UX-2664 (the
              pool grows back beside a small growing job), UX-2665 (active page cache is free), UX-2666 (a make's token is
              waited for)
filed         the seven above, and UX-2667 (a lull or a shortage beside an ended large job narrows the pool), open
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

Scripted memory, the real controller: 6 GiB jobs on 118 GiB pass the memory on 373 ticks of 3,000 on main and 67 here, 2.8
GiB jobs on 28 GiB on 406 and 88; jobs that fit keep the full pool. In real builds
under a 13 GB cap no build failed and none was killed, with the change or without; what falls is the time with more than 9
GB of processes, from 25 s to 4 to 7. The peak and the wall do not move past their spread.

## The gates

- **Design**: eight breaker passes, 13 new Highs, all in `UX-2610`'s `## Attacks`. The last four turned on what lets a token
  come back; the final rule gives none back past main's own sum, so no ninth pass was run on it: it only removes.
- **Verifier**: on v7, seven rows held and one in part; on v11, the code does what the Decision says; four sentences corrected.
- **Tests**: the jobserver list, 1,803 passed and 5 skipped; 45 mutations, each red.
- **Stock and `--plan` runs** answer as main's gate: 37,500 fuzzed answers and 120 seeded runs of 400 ticks.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-2610 | design and code, passes 1 to 8: 13 new Highs, every one answered | 2390k | 103 | 165.3 m | $17.48 |
| breaker | opus-5-6 | high | UX-2610 | steward's pass on 454, 455 and 458 joined: 1 High and 1 Medium in the join, so 455 waits; 2 Lows | 204k | 54 | 32.9 m | $2.95 |
| architect | opus-5-6 | high | UX-2610 | v4 changed in three places, v6 taken | 606k | 42 | 49.5 m | $5.03 |
| verifier | opus-5-6 | high | UX-2610 | v7: 46 existing tests red, two Mediums, five guards that could not fail; v11 re-read | 508k | 28 | 46.5 m | $3.29 |
| verifier | opus-5-6 | high | UX-2610 | on v6; stopped when pass 5 changed the design | 74k | 12 | 2 m | $0.55 |
| advisor | fable-5-2 | high | UX-2610 | Ruslan asked for a second opinion: ship the third design's idea, no larger reserve | 80k | 5 | 2.5 m | $1.29 |
| session | opus-5-6 | unknown | UX-2610 | measured six gaps, eleven designs, eight rows filed, eight closed | 1085k | 265 | 173.1 m | $22.62 |

## Breaker Lows

- low · `tools/jobserver/controller.py` · ordering · slow · one shortage can take two tokens, the wait's and the ticket's · `over by one, pool 12: new 10, main 11`
