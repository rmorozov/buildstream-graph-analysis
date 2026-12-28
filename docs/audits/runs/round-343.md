# Agent runs: round 343

| round | agent | model | task | tokens (fresh: input + cache creation, `UX-710`) | tool calls | wall | cost | outcome | what cost the most / what went wrong |
|---|---|---|---|---|---|---|---|---|---|
| 343 | session | opus-5-6 | UX-4120, UX-4021 | 529k | 118 | 85.3 m | $10.12 | both rows closed, one of them filed here | a mutation run piped through tail and cut off showed nothing; it logs each result now |
| 343 | verifier | sonnet-5-6 | UX-4120, UX-4021 | 255k | 25 | 23.7 m | $1.27 | nine findings, seven of them faults, all reproduced and fixed | its limit of 25 min left the mutation tables unread |
