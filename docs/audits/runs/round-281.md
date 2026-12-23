# Agent runs: round 281

| round | agent | model | task | tokens (fresh: input + cache creation, `UX-710`) | tool calls | wall | cost | outcome | what cost the most / what went wrong |
|---|---|---|---|---|---|---|---|---|---|
| 281 | breaker | opus-5-6 | UX-2758 design and code | 148k | 35 | 34.2 m | $1.84 | 7 Lows, 4 pre-existing: 2 fixed, 1 accepted | Python's subprocess resets both signals in its child and hid the difference from the first probe |
| 281 | session | opus-5-6 | UX-2758 | 287k | 67 | 43.1 m | $5.49 | 1 row closed, 3 filed | the wrapper tests ran past a 560 s foreground limit and were run again in the background |
