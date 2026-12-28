# Agent runs: round 311

| round | agent | model | task | tokens (fresh: input + cache creation, `UX-710`) | tool calls | wall | cost | outcome | what cost the most / what went wrong |
|---|---|---|---|---|---|---|---|---|---|
| 311 | session | opus-5-6 | early cutoff design | 309k | 79 | 75.5 m | $5.99 | five routes tried; 75 of 75 predicted elements answered on two real updates | push-check needed /usr/bin/time; most of the wall is two runner jobs |
| 311 | advisor | fable-5-2 | early cutoff design | 107k | 20 | 4.7 m | $2.02 | measure on the owner's project first; found the byte comparison in data already saved; three claims corrected | none |
