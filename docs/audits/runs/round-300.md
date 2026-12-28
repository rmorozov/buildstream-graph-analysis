# Agent runs: round 300

| round | agent | model | task | tokens (fresh: input + cache creation, `UX-710`) | tool calls | wall | cost | outcome | what cost the most / what went wrong |
|---|---|---|---|---|---|---|---|---|---|
| 300 | verifier | sonnet-5-6 | UX-3450..UX-3452 | 417k | 76 | 24.7 m | $2.68 | HOLD on 3 rows, 22 findings, all fixed | random projects against a real bst found what the row's examples did not |
| 300 | verifier | sonnet-5-6 | UX-3450, UX-3451 | 138k | 45 | 9.7 m | $1.20 | HOLD on 2 rows, 9 findings: 8 fixed, 1 documented | the sweep it was given had none of the project.conf shapes that missed |
| 300 | session | opus-5-6 | UX-3450..UX-3452 | 846k | 341 | 73 m | $20.42 | built the batch, rewrote the `blast` answer once | the first version went through the path that reads `bst show`, and every shape of target had its own hole |
