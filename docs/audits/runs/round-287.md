# Agent runs: round 287

| round | agent | model | task | tokens (fresh: input + cache creation, `UX-710`) | tool calls | wall | cost | outcome | what cost the most / what went wrong |
|---|---|---|---|---|---|---|---|---|---|
| 287 | breaker | opus-5-6 | UX-3182 design, two passes | 272k | 53 | 17.2 m | $3.17 | 7 Highs, 13 Mediums, each answered or accepted | the prototype ran on a plain make's pool, so bga's own controller and scheduler had never met a loan |
| 287 | session | opus-5-6 | UX-3182, UX-3270..UX-3275 | 472k | 100 | 51.3 m | $8.48 | designed, 6 rows filed, none closed | the slot's design was wrong twice before a prototype killed a whole make |
