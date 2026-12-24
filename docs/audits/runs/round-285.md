# Agent runs: round 285

| round | agent | model | task | tokens (fresh: input + cache creation, `UX-710`) | tool calls | wall | cost | outcome | what cost the most / what went wrong |
|---|---|---|---|---|---|---|---|---|---|
| 285 | breaker | opus-5-6 | UX-2963 | 144k | 31 | 39.9 m | $1.81 | design and prototype: two new Highs, four Mediums, two Lows, all answered | the fake bst did not count its signals |
| 285 | advisor | fable-5-2 | UX-2960 | 65k | 4 | 0.8 m | $0.77 | chose the wait at 80%, asked for the status line and the refused-lock line | none |
| 285 | breaker | opus-5-6 | UX-2963 | 140k | 31 | 24.8 m | $1.67 | code pass 2: no new High, four Mediums fixed, four Lows | the fake bst's shebang and its direct-child steps hid two finds |
| 285 | verifier | opus-5-6 | UX-2963 | 132k | 39 | 65.5 m | $1.69 | six rows hold, one did not: two Mediums and a Low fixed, one Low accepted | make lint takes over 110 s on shared cores |
| 285 | breaker | opus-5-6 | UX-2963 | 90k | 19 | 83.8 m | $1.02 | code pass 3, the answers alone: no new High, two Mediums and a Low fixed | the real-bst probe takes only some SECS |
| 285 | session | opus-5-6 | UX-2963 | 661k | 165 | 134.6 m | $13.49 | seven rows built, falsified and closed; UX-3230 filed | each independent read found an input the fake bst does not have |
