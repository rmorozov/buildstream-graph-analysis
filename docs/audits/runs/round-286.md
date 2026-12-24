# Agent runs: round 286

| round | agent | model | task | tokens (fresh: input + cache creation, `UX-710`) | tool calls | wall | cost | outcome | what cost the most / what went wrong |
|---|---|---|---|---|---|---|---|---|---|
| 286 | breaker | opus-5-6 | UX-3100 | 653k | 71 | 85.2 m | $7.86 | a design pass and six code passes: 8, 6, 1, 2, 2, 1 and 1 new Highs; two designs dropped, all but one residual answered | each answer that read a missing frame as proof met a frame that was only hidden; shared build names changed under it twice |
| 286 | guard-auditor | haiku-5-5 | UX-3100 | 145k | 32 | 9.5 m | $0.22 | seven doubtful guards; one read nothing after the design changed, rewritten | the mutation log was older than the tree |
| 286 | verifier | opus-5-6 | UX-3100 | 288k | 31 | 19.6 m | $2.20 | one High: the log reader stopped at END's new word; four Mediums, answered or written as residuals | the tree moved under it once |
| 286 | breaker | opus-5-6 | UX-3100, UX-3101, UX-3102 | 511k | 88 | 67.8 m | $5.75 | five more passes, each on the answer to the last: 1, 2, 1, 1 and 0 new Highs; two cures taken out, the third held | each High needed two things no matrix joined: a child in a handler, a library's constructor, sharers under a filter |
| 286 | session | opus-5-6 | UX-3084, UX-3100..UX-3102 | 972k | 268 | 204.6 m | $21.52 | two rows built, falsified and closed; two more built and taken out | nine passes of patching before the one that asked for main's own code plus a wait |
