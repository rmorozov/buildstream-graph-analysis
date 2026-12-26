# Agent runs: round 320

| round | agent | model | task | tokens (fresh: input + cache creation, `UX-710`) | tool calls | wall | cost | outcome | what cost the most / what went wrong |
|---|---|---|---|---|---|---|---|---|---|
| 320 | walker | sonnet-5-6 | UX-3720 | 111k | 28 | 6.1 m | $0.65 | walk seed 12, driving half: report, four new filings | the venv it was given had no buildstream-plugins |
| 320 | session | opus-5-6 | UX-3720 | 515k | 68 | 102.3 m | $6.45 | the 0.9.0 cut, made twice | the base moved after the first cut |
