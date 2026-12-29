# Agent runs: round 346

| round | agent | model | task | tokens (fresh: input + cache creation, `UX-710`) | tool calls | wall | cost | outcome | what cost the most / what went wrong |
|---|---|---|---|---|---|---|---|---|---|
| 346 | session | opus-5-6 | UX-2412, UX-4040, UX-4101, UX-4180, UX-4181, UX-4183 | 753k | 310 | 305.4 m | $18.65 | six rows closed, three of them filed here | a session cannot download an artifact, so a reading of ids costs a CI run |
