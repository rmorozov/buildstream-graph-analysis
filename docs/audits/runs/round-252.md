# Agent runs: round 252

| round | agent | model | task | tokens (fresh: input + cache creation, `UX-710`) | tool calls | wall | cost | outcome | what cost the most / what went wrong |
|---|---|---|---|---|---|---|---|---|---|
| 252 | advisor | fable-5-2 | UX-2690 | 146k | 39 | 20.2 m | $3.55 | merge after fixes, 7 findings, 6 fixed | its count of flaky families did not subtract the fixes already on main |
| 252 | session | opus-5-6 | UX-2690 | 541k | 157 | 109.1 m | $10.50 | measured, sharded, bounded, reviewed and closed six rows | a killed mutation run left its mutation in ci.yml; the merge step was only ever tested inside pytest |
