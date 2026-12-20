# Round 235 - lane F: the killed tree's books, the replayed failure, the ticket count: UX-2226, UX-2356, UX-2236 closed; UX-2354 open

Run on 2026-12-20 on `claude/project-thread-wzr0sf`, base main `352fe7404`, head `a8e7c2cff`. Lane F of the 2026-12-20
backlog overview. The three rows were moved by the session with `dev_close_task.py --move --note-file` before this closer
ran (`closed/0014.md`); UX-2354 stays open. This closer wrote the round document, the ledger rows and the README rows for
the four filings, and moved no row.

```text
closed        UX-2226 (a retried failed build's cached failure named as an earlier build's error; stale-hook premise
              falsified on bst 2.8.0 and 2.8.2), UX-2356 (tickets_booked on the controller's final rows; shares() reads
              v4 reductions), UX-2236 (a killed or unarmed tree's unseen loss reads null _UNSEEN/_UNARMED; lab kill 4/4 null)
open          UX-2354 (In Progress: container head off 0.43-0.57 s against auto 0.51-0.80 s; the x64 CodSpeed `mixed`
              reading is owed)
filed         UX-2430 (Low, bst grpc fetch deadlock on Ctrl-C), UX-2431 (Low, the build's casd outlives the capture),
              UX-2432 (Low, SIGHUP leaves the keeper running), UX-2433 (Low, two pool books read too softly)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## The fix

- UX-2226: a replay is read from the Pipeline header's failed state; `build_outcome.replayed_failures`; the report names it first.
- UX-2356: the controller's final rows carry `tickets_booked`; `jobserver_pool` publishes it; the arms line and the v4 shares read it.
- UX-2236: a killed tree's rowless make tokens read null unseen (latch K/N, witnessed final scheduler refund), never false.
  CI runs 20 late-kill acceptance runs in its killed-bst step.
- UX-2354 (open): the jobserver arm execs bst beside its `show` when max-jobs is predictable; the head cut is measured, the
  x64 reading is not.

Commits: 20 on `352fe7404..a8e7c2cff`, including the merges `86e90efd5` (UX-2236), `f389a4cb3` (UX-2226), `6fb80e873`
(UX-2356) and `ee145c9a7` (UX-2354, row stays open).

## Reviews

- Design gate, UX-2236: 2 breaker passes (pass 1: 2 High; pass 2: 0).
- Design gate, UX-2354: 3 passes (pass 1: 2 High; pass 2: 2 High, reshaped to v3; pass 3: 0).
- Design gate, UX-2356: 1 pass (2 Medium).
- Merged-head breaker: 0 High, 1 Medium (the Ctrl-C hang is bst's own grpc deadlock; plain bst hangs 1 of 11 too), 2 Low.

## Known cost

- The Agents table below is the ledger's own figures: `dev_track_cost.py --ledger` on each run's transcript, under
  `/root/.claude/projects/-home-user/6d21d500-5ba8-5c82-876f-f98bee0e7af3/subagents/`. The lane's brief carried the harness
  usage line instead, and the two differ: UX-2236's implementer is 2019k fresh in the ledger against 299,970 in the brief,
  and its verifier 601k against 127,542. The ledger's measure is the one the rows use; the brief's figures are not carried.
- The session row is the parent transcript `6d21d500-5ba8-5c82-876f-f98bee0e7af3.jsonl`, read as the lane's own session.
- The closer's own run is not a row: it has not finished.
- Verifier and guard-auditor outcomes are not in the brief and are `—`.

## Agents

Each row in `docs/audits/agent-runs.md` (`UX-1908`). Tokens are fresh input plus cache creation; tool calls and wall are the
ledger's; cost is the ledger's, at the response's own model.

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| architect | opus-5-5 | high | UX-2236 design v1+v2 | Decision v1 then v2; breaker runs next | 316k | 82 | 39.3 m | $4.60 |
| architect | opus-5-5 | high | UX-2354 design v1+v2+v3 | Decision v3 after two breaker passes with High | 476k | 85 | 55.9 m | $5.68 |
| researcher | sonnet-5-5 | high | UX-2226 retry on bst 2.8.0 | replay read from the cached failure | 69k | 34 | 17.2 m | $0.48 |
| breaker | opus-5-5 | high | UX-2354 design pass 1 | 2 High | 86k | 33 | 35.1 m | $1.40 |
| breaker | opus-5-5 | high | UX-2236+2356 design pass 1 | UX-2236 2 High; UX-2356 2 Medium | 95k | 43 | 35.5 m | $1.79 |
| breaker | opus-5-5 | high | UX-2354 design pass 2 | 2 High; reshape to v3 | 99k | 46 | 51.2 m | $2.02 |
| breaker | opus-5-5 | high | UX-2236 design pass 2 | 0 High | 125k | 43 | 50.4 m | $2.45 |
| breaker | opus-5-5 | high | UX-2354 design pass 3 | 0 High | 84k | 36 | 63.8 m | $1.52 |
| implementer | sonnet-5-5 | high | UX-2226 replay detection | replayed cached failure named | 332k | 76 | 72.4 m | $1.93 |
| implementer | sonnet-5-5 | high | UX-2356 ticket count | tickets_booked on the final rows | 200k | 51 | 90 m | $1.06 |
| implementer | sonnet-5-5 | high | UX-2354 track A | probe installs the prebuilt wheel | 290k | 78 | 105.2 m | $2.06 |
| implementer | opus-5-5 | medium | UX-2236 killed-tree books | rowless tokens read null unseen | 2019k | 198 | 225.1 m | $19.80 |
| implementer | opus-5-5 | medium | UX-2354 track B | bst show beside bst when max-jobs predictable | 1738k | 172 | 245.4 m | $18.37 |
| verifier | sonnet-5-5 | high | UX-2226 verifier | — | 47k | 21 | 58.6 m | $0.30 |
| verifier | sonnet-5-5 | high | UX-2356 verifier | — | 92k | 19 | 84 m | $0.40 |
| verifier | opus-5-5 | high | UX-2236 verifier | — | 601k | 68 | 196.6 m | $4.84 |
| verifier | opus-5-5 | high | UX-2354 verifier | tracks A and B | 256k | 69 | 232.3 m | $3.34 |
| integrator | sonnet-5-5 | high | round 235 merge | lane F merged | 71k | 75 | 287.1 m | $0.76 |
| guard-auditor | sonnet-5-5 | high | round 235 guard audit | — | 95k | 18 | 292.9 m | $0.45 |
| implementer | opus-5-5 | medium | lane F merged-head follow-ups | merged-head findings and guard gaps fixed | 1066k | 167 | 424.5 m | $11.29 |
| breaker | opus-5-5 | high | lane F merged head | 0 High; 1 Medium, 2 Low | 229k | 81 | 312.8 m | $3.24 |
| session | opus-5-5 | unknown | lane F: UX-2226, UX-2356, UX-2236 closed; UX-2354 open | three rows closed, UX-2354 open, four filed | 600k | 141 | 418.1 m | $10.43 |

The session row's effort is unknown: the brief does not name one.
