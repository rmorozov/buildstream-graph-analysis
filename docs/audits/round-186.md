# Round 186 - lane 2 of seven: UX-1535, UX-1537, UX-1558 closed; UX-1590, UX-1591 filed

Run on 2026-12-04 on `claude/project-thread-krn3pk`, base `origin/main` 096c0fd03. Lane 2 of seven parallel lanes after
PR #365 (lanes 185-191 run at once). The gate (`make push-check`) and the push are the session's; this document is
written before them.

```text
closed        UX-1535 UX-1537 UX-1558 (three rows)
filed         UX-1590 UX-1591 (two rows, one commit)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## What closed

- `UX-1537`: an interrupted pool stop still copies the books out (`7ce7aefe6`). Verifiers PASS on both runs.
- `UX-1535`: an interrupt in pool teardown leaks nothing (`d469b2b1f`). Both verifiers HOLD: a real SIGINT between the
  `except` and the deferral leaked all 9 fds, and the row's mutation reddened only a direct test while the retry held
  the pins.
- `UX-1558`: an interrupt names its row (`d469b2b1f`). Both verifiers PASS.

**Deviation:** `UX-1535` and `UX-1558` share one commit, `d469b2b1f`, because `UX-1558`'s rows run under `UX-1535`'s
guard.

## Filed

- `UX-1590`: a finding of the round-186 breaker, outside the pool.
- `UX-1591`: a suspect of the round-186 breaker.

## Breaker

Six passes, all opus, on the narrow version and then on each fix.

- Pass 1 attacked the narrow version: 7 failures reproduced, 5 closed by widening the guard, `UX-1590` and `UX-1591`
  filed; 3 unguarded mutations (M15, M23, M24) now guarded.
- Pass 2 attacked the fix. Its one new failure was a signal at the guard's own entry (14 of 60), fixed and guarded;
  2 unguarded mutations (N2, N10) now guarded. Re-runs came back at 0 of 2000, 0 of 20000 and 0 of 1000.
- Pass 5 attacked the answer to Codex's P2: a retried restore still left the mask blocked in 3 to 10 of 20000.
  The restore now gives the mask back first, and a closed guard's `_on` forwards.
- Pass 6 found a storm-only mask leak with a second thread alive (`UX-1649`) and a harness that interrupts an actor
  off the main thread (`UX-1648`); both filed after the merge.

## Agents

Ledger rows: `docs/audits/agent-runs.md`, nine rows for round 186, all launched by the session. The session wrote the
code itself (a judgement row), so no implementer ran. Cost is `unknown`: the brief carried no transcript paths and
`dev_track_cost.py --ledger` was not run against them.

| role | model | effort | task | outcome | tokens | tool calls | wall |
|---|---|---|---|---|---|---|---|
| verifier | opus | high | `UX-1535`, `UX-1537`, `UX-1558` | 1535 HOLD; 1537 PASS; 1558 PASS | 64k | 33 | 16 m |
| verifier (blind) | haiku | high | `UX-1535`, `UX-1537`, `UX-1558` | 1535 HOLD; 1537 PASS; 1558 PASS | 47k | 12 | 9.8 m |
| breaker pass 1 | opus | high | `UX-1535`, `UX-1537`, `UX-1558` | 7 reproduced; UX-1590, UX-1591 filed | 116k | 67 | 34.1 m |
| breaker pass 2 | opus | high | `UX-1535`, `UX-1558` (resumed) | 1 new, fixed and guarded | 157k | 23 | 17.6 m |
| breaker pass 3 | opus | high | `UX-1535` (resumed) | 2: entry interrupt dropped (21 of 80), pre-guard close skipped (8 of 60); both fixed | 27k | 25 | 13.4 m |
| breaker pass 4 | opus | high | `UX-1535` (resumed) | 1: early interrupt lost to a retried close's error (3 of 580), fixed; 1 of 240 left | 9k | 10 | 22 m |
| breaker pass 5 | opus | high | `UX-1535`, Codex's P2 (resumed) | 1: the retried restore left the mask blocked (3 to 10 of 20000); fixed | 9k | 7 | 1.4 m |
| breaker pass 6 | opus | high | the forwarding fix (resumed) | 2: storm mask leak (38 of 80000), harness off-main interrupt (6 of 120 seeds); `UX-1648`, `UX-1649` filed | 237k | 32 | 13 m |
| researcher | sonnet | high | architecture review 43 | UX-1592..UX-1595 filed | 213k | 113 | 10.1 m |

The pass-2 figure is cumulative for the resumed agent, cut once by a 5-hour usage limit at 02:21Z.

The review cadence guard came due on CI (26 closed since review 42); review 43 rides this round for every lane.
