# Agent runs: round 370

| round | agent | model | task | tokens (fresh: input + cache creation, `UX-710`) | tool calls | wall | cost | outcome | what cost the most / what went wrong |
|---|---|---|---|---|---|---|---|---|---|
| 370 | session | opus-5-6 | UX-4524, UX-4525 | 441k | 118 | 405.9 m | $8.09 | 15 builds on 8 CPUs: the pool took 0.94 to 1.01 of the time; one row closed, one filed | most of the wall time is paid builds; three starts ended at slow downloads |
