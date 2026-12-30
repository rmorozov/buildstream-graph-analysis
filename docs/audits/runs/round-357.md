# Agent runs: round 357

| round | agent | model | task | tokens (fresh: input + cache creation, `UX-710`) | tool calls | wall | cost | outcome | what cost the most / what went wrong |
|---|---|---|---|---|---|---|---|---|---|
| 357 | session | opus-5-6 | UX-4321 | 522k | 116 | 74.0 m | $9.23 | one row closed, UX-4400 filed | the gate's answer to one null was changed three times |
| 357 | breaker | opus-5-6 | UX-4321 | 156k | 32 | 8.4 m | $1.71 | the design: 1 High, 4 Medium, 11 Low | a throwaway hook had to be raced by hand |
| 357 | breaker | opus-5-6 | UX-4321 | 589k | 49 | 52.3 m | $5.30 | the code, five passes: 0 High, 5 Medium, all fixed | its own advice opened two of them |
| 357 | verifier | sonnet-5-6 | UX-4321 | 329k | 51 | 26.9 m | $1.55 | the null taken for an old hook, stale text, two red gates | a sweep of 489 files, stopped at 6% |
