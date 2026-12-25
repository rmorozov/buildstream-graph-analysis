# Agent runs: round 307

| round | agent | model | task | tokens (fresh: input + cache creation, `UX-710`) | tool calls | wall | cost | outcome | what cost the most / what went wrong |
|---|---|---|---|---|---|---|---|---|---|
| 307 | verifier | sonnet-5-6 | UX-3410, UX-3411, UX-3412, UX-3413 | 682k | 63 | 44.4 m | $2.64 | PASS on one, HOLD on three; an exported page kept its author's path | 37 failures to sort into old and new: /usr/bin/time and bwrap were missing |
| 307 | session | opus-5-6 | UX-3410, UX-3411, UX-3412, UX-3413 | 332k | 71 | 65.3 m | $6.30 | designed, built, measured, closed | the whole suite, 35 min, ran before the verifier's fixes |
