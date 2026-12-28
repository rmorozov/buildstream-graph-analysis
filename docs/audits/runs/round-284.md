# Agent runs: round 284

| round | agent | model | task | tokens (fresh: input + cache creation, `UX-710`) | tool calls | wall | cost | outcome | what cost the most / what went wrong |
|---|---|---|---|---|---|---|---|---|---|
| 284 | walker | sonnet-5-6 | outsider walk, examples/06: found UX-3220..UX-3229 | 90k | 24 | 463.7 m | $0.54 | 2 matches and 1 partial of 3 planted faults, build 43.7% faster, 10 stalls | it saw the example's comments naming the faults |
| 284 | architect | opus-5-6 | UX-3220..UX-3229 shapes | 203k | 34 | 10.3 m | $1.86 | ten Decisions, four premises corrected |  |
| 284 | implementer | sonnet-5-6 | UX-3220, 3223, 3224, 3225, 3228 | 2294k | 211 | 160.6 m | $11.18 | five rows, three held and fixed; a one-minute sweep over 887 random run stores found two breaks its targeted tests missed |  |
| 284 | implementer | sonnet-5-6 | UX-3221, 3222, 3226, 3227, 3229 | 1856k | 186 | 177.4 m | $10.05 | five rows, two held and fixed; correlate's replay waited on build edges alone, found by a sweep over random graphs |  |
| 284 | verifier | haiku-5-5 | UX-3221, 3222, 3226, 3227, 3229 (blind haiku) | 50k | 20 | 65.6 m | $0.02 | passed all five; ran no mutation and missed both holds the sonnet verifier found |  |
| 284 | verifier | sonnet-5-6 | UX-3220, 3223, 3224, 3225, 3228 | 542k | 78 | 156.9 m | $3.00 | holds on 3220, 3224, 3228, then one on the re-check, all fixed; a real BuildStream sequence | a 20-minute 471-file selection with 39 base reds |
| 284 | verifier | sonnet-5-6 | UX-3221, 3222, 3226, 3227, 3229 | 629k | 80 | 203.4 m | $3.42 | holds on 3222 and 3227, then three on the re-check of the joined head, all fixed | a guard left red by the session's own last edit, visible only by running it |
| 284 | session | opus-5-5 | UX-3220..UX-3229 | 2121k | 451 | 6667.6 m | $36.41 | filed, briefed, joined and closed | covers the whole session: the transcript is not bounded by time here (it also holds round 265 and the skills analysis from 2026-12-19) |
