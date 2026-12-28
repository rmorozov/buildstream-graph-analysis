# Round 261 - the token pool's books after a crash, an outage and a cut

Run on 2026-12-23 on `claude/project-thread-nlv17o`, base main `c8243efc6`. Ruslan asked for the next batch of robustness
fixes and queued this lane, P, behind lanes W and G (05:54Z). Repros, fuzzers and the refuted route's patch are in
`/mnt/project-files/lane-p-round-261/`.

```text
closed        UX-2671 (the patched walk's last count), UX-2730 (a pending close takes its own exit's holds only), UX-2613
              (after a cut nobody is paid on the ledger's silence), UX-2654 (an interrupted pool accuses nobody), UX-2822 (review 60: any slot can set the wall)
left open     UX-2667 (a lull beside an ended large job narrows the pool): its route was built, attacked and refuted
filed         UX-2820 (a bst that catches the signal and exits by itself reads unbalanced, as on main), UX-2821 (a take between
              the final's two reads counts twice, as on main)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

| | main | here |
|---|---|---|
| six failed ledger reads over an exit, the holder lives | 5 of 4 | 4 of 4 |
| the same, the holder dies | 3 of 4 | 4 of 4 |
| a cut ledger beside live holders | 6 of 3 | 3 of 3 |
| ledgers cut at a random refresh, 1,500 seeds past the pool | 65 | 2, both red on main |
| patched walk, seeds 0-1699 | 2 red | 0 |
| a build a signal ended, one token out | `balanced: false` | `null`, unseen 1 |

`UX-2730` and `UX-2613` were one mistake: the broker read a ledger's silence as evidence. A close now covers only the rows that
were down at its exit, and after a cut an element with tokens out is paid by bytes alone.

`UX-2667`'s route let a lull widen the pool by what the ended job had used. Past use does not bound the next job's, so four
of the breaker's runs met the OOM killer where main survives. It needs the plan's peak; the task file has the attacks.

## The gates

- **Breaker**: one pass on the memory gate (4 Highs, withdrawn), three on the books (2, 1, 0 new Highs). No pass after the
  verifier's answers: they are a `.get` in `_repay` and a helper around the tracer's signal test.
- **Verifiers**: the sonnet one found one existing test red, lint and sizes; its High was in a clause pass 2 had already removed.
  The blind one found an untested term in the walk's oracle, two misstated figures and an unnamed case, all answered.
- **Guard-auditor**: 27 of 28 guards can fail; the pinned walk schedule is a proxy, kept on purpose: it says when the harness's
  draws move.
- **Mutations**: 26 over `broker.py`, `audit.py`, `controller.py`, the tracer and the harness, each red.
- **Sizes**: six files grew past their cells, `broker.py` by 40 lines, adopted with `--force`.
- **Codex**: nothing on `1bc6b4bcc`; one P2 on the joined head, a row whose newline lands after the exit, fixed in `UX-2730`.
  A fourth pass on that fix: 0 Highs, one Low (a glued line read in quadratic time), fixed: 12,000 rows in 0.03 s, from 5.6 s.
- **The joined head**: with lane W's relay (PR 472) the steward's breaker found no High and no Medium, the harness 0 red of 2,001.

## Breaker Lows

- low · `tools/jobserver/audit.py` · failed-write · wrong-figure · a size that cannot be read misses a row that landed after the tail's last read · `books/mark.py chmod`
- low · `tools/bst_native_build_tracer.py` · signal · wrong-figure · a `bst` that catches the interrupt and exits 255 by itself reads `false`, as on main · `books/tr2.py fullcatch`
- low · `tools/jobserver/audit.py` · scale · slow · 1,000 exits left open by one outage make 50,000 rows take 6.2 s to read, 0.44 s with none · `books/marks_scale.py`
- low · `tools/jobserver/controller.py` · ordering · wrong-figure · a client that takes and writes its row between the final's vault count and its ledger read is counted twice, on main too · `merge-steward/joint-472-474-breaker/stoprace.py TREE 0.02 300`

## Agents

| role | model | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | UX-2667 | design: 4 High, 3 Medium, 2 Low; the route is withdrawn | 114k | 19 | 100 m | $1.27 |
| breaker | opus-5-6 | UX-2730 | three passes, UX-2613 too: 2, 1, 0 new Highs | 518k | 76 | 137.9 m | $6.20 |
| verifier | sonnet-5-6 | UX-2730 | all four rows: 1 real red, lint and sizes, 1 High already gone, 2 residuals named | 416k | 53 | 36.3 m | $2.02 |
| guard-auditor | haiku-5-5 | UX-2730 | 28 guards: 27 can fail, 1 proxy kept (a pinned schedule) | 134k | 36 | 8.1 m | $0.21 |
| verifier | haiku-5-5 | UX-2671 | blind: 4 real holds, all answered | 562k | 136 | 60.7 m | $1.81 |
| session | opus-5-6 | UX-2730 | one route withdrawn, four rows designed, built, answered three breaker passes and closed | 787k | 190 | 158.5 m | $15.28 |
| breaker | opus-5-6 | UX-2730 | pass 4, the row's end: 0 Highs, 1 Low, fixed | 79k | 22 | 85.9 m | $0.93 |
