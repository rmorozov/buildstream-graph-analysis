# Round 193 - jobserver follow-ups, shutdown and broker lane: UX-1648, 1650, 1655, 1656, 1657 closed; UX-1700, 1701 filed

Run on 2026-12-04 on `claude/project-thread-73i6lu`, base `origin/main` 02686548f, one lane of the jobserver follow-ups
round under the merge steward. The gate (`make push-check`) and the push are the session's. This document is written
before them, and the steward catches the branch up and merges it.

```text
closed        UX-1650 UX-1655 UX-1656 UX-1657 (fixes)  UX-1648 (premise falsified by UX-1655)
filed         UX-1700 (the restore leaves a forwarding handler)  UX-1701 (a stop-hang suspect, pre-existing)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## What closed

- `UX-1655` (High): `early.py early` (three real SIGINTs on the main thread) wrote no broker row on main. Now it writes
  the error row and the final row. There are two layers. The teardown guard resumes its swap after an interrupt
  cuts it. A stop's rows are retried in place and by the next stop, each written once. Deviation: the retry belongs to
  `PoolShutdown` (`_unrecorded`), and `worker.stop` never runs twice.
- `UX-1650`: harness seed 2356 is green. `_put_tokens` books each write on its owner as it lands. The breaker found
  that a real SIGINT landing inside the write raised before the booking (80 of 83). `_send_home` now runs
  signals-held on the main thread: 0 of 210 unbalanced.
- `UX-1656`: seed 4808 is green. Once the decisions file has started over, `_expire_unclaimed` refunds nothing
  before stop. Deviation: the gate is blanket and never resets.
- `UX-1657`: a dead `acquire tokens:0` holder now closes with a zero-token `closed` row, in both the controller's
  audit and the broker's.
- `UX-1648`: closed as falsified. The stopper is the main thread. Walk seeds 0-199: 0 red. The harness keeps
  injecting on any thread.

## Mutation tables, summarised

| row | mutations | reddened |
|---|---|---|
| UX-1655 | 4 (one install try; no later record; both and no in-step retry; entry interrupt not re-raised) | 1; 1; 3; 1 |
| UX-1650 | 2 (book after the loop; no signals-held) | 2; 1 |
| UX-1656 | 1 (refund after a restart) | 1 |
| UX-1657 | 2 (controller branch skipped; broker branch skipped) | 1; 1 |

## Breaker and verifiers

One breaker pass on the lane's own diff (opus, effort high). It reproduced 2 failures and 1 suspect. The refund
write's window is fixed under `UX-1650`. The restore's forwarding handler is `UX-1700` (Low): the code is unchanged,
and every forward reaches the caller's handler. The suspect is a pool-stop storm hang, read 1 of 200 on main and
1 of 200 on the branch with `poolstorm5.py 200 193`, and is `UX-1701`.

The sonnet verifier passed all five rows. It found `dev_sizes.py --check` red, so five file-size cells are adopted,
and it found the broker's close unguarded. The blind Haiku verifier held three rows. It found an equivalent
mutant in UX-1657's named mutation, an unguarded re-raise in UX-1655, and two Outcome claims it could not reproduce.
Each was answered with a guard or a corrected Outcome.

## Agents

Ledger rows: `docs/audits/agent-runs.md`, three rows for round 193. The session wrote the code itself (judgement
rows), so no implementer ran.

| role | model | effort | task | outcome | tokens | tool calls | wall |
|---|---|---|---|---|---|---|---|
| breaker | opus | high | the lane's diff | 2 reproduced, 1 suspect; UX-1700, UX-1701 filed | 90k | 38 | 11.2 m |
| verifier | sonnet | high | five rows | all PASS; sizes red, broker guard missing | 59k | 33 | 13.3 m |
| verifier (blind) | haiku | high | five rows | 3 HOLD, answered | 102k | 48 | 6.3 m |
