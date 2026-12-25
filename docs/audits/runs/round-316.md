# Agent runs: round 316

| round | agent | model | task | tokens (fresh: input + cache creation, `UX-710`) | tool calls | wall | cost | outcome | what cost the most / what went wrong |
|---|---|---|---|---|---|---|---|---|---|
| 316 | session | opus-5-6 | UX-3275 | 372k | 63 | 137 m | $5.96 | 33 builds against a real BuildGrid; the two-host half stays open | a worker's mount namespace hid its casd's staged trees; most of the wall is unattended builds |
