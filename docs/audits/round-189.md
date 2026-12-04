# Round 189 - escape classifier: six rows closed, UX-1620 filed

Run on 2026-12-04 on `claude/project-thread-vy957a` (lane 5a of the jobserver thread; main merged at `5b7b67f5d`,
head `953e2d438` before this close). The breaker pass was running at close; its row and findings are added by the
session. The gate (`make push-check`) and the push are the session's; this document is written before them.

```text
closed        UX-1538 UX-1549 UX-1556 UX-1561 UX-1565 UX-1566 (six rows, Done)
filed         UX-1620 (Medium, Not Started)
index         derived: `dev_close_task.py --counts` (printed, not committed)
spread        derived: `dev_touching.py --spread` 37-230 of 990 test files (printed, not committed)
```

## What closed

- `UX-1538`: the no-plane-2 diagnosis names a static sysroot when the shim ran (`77a583783`, merged `920a18f47`).
  Both verifiers held (sonnet and haiku), on the witness, the call-site wiring and the size baseline; the fix pass is in
  the merge. `953e2d438` names `bst_untraced_cause.py` on the fixing guide's map.
- `UX-1549`: a samu under an inherited auth is an escape row of its own (`8607af8d2`). Opus verifier passed it; the
  classifier route is not a samurai client (see judgement calls).
- `UX-1556`: `width_used` names drivers by program (`samu`, `ninja-build` added) and counts work beside a background
  sub-make (`60367e092`). Opus and haiku verifiers passed it; the refused third option (an inherited-auth process as
  driver) is disclosed in its Outcome.
- `UX-1561`: an escape whose argv is unread names no make (`b8d8fe218`, merged `ded5cddb2`). Held twice by both
  verifiers on the leaf and the clipped leaf; reworked.
- `UX-1565`: the escape reader sweeps events in time order into live counters, with a reorder buffer and ghosts
  (`840cfbfa9`). Held once by both verifiers; reworked.
- `UX-1566`: the pool-escape saving bound is the wall less `max(longest clipped leaf, work / (used + idle))`
  (`2c0a952f8`, merged `ded5cddb2`). Held twice by both verifiers (longest job to leaf, leaf clipped); reworked.

## What is open

- None of this round's rows stay open.

## Filed

- `UX-1620` (Medium): a forked child that exits through `exit()` writes its END under its parent's pid (`52e66ecbb`).

## Judgement calls

These are the session's, recorded in the rows' Outcomes:

- `UX-1549`: the classifier route is not a samurai client. The row names the escape; no client is added.
- `UX-1566`: the bound is wall less `max(longest clipped leaf, work / (used + idle))`.
- `UX-1561`: the finding stops claiming a make under argv=unread.
- `UX-1565`: a reorder buffer, live counters and ghosts.

## Measurement

Command (the guard's reader, run per shape at 200,000 children; peak `sys.getallocatedblocks()` over the read, in a subprocess):

```text
PYTHONPATH=.:tests python3 -c "from tests.unit import test_the_escape_reader_folds_finished_subtrees as t; \
  print(t._growth_blocks(<tmp dir>, 200000, '<shape>'))"      # also: pytest -q tests/unit/test_the_escape_reader_folds_finished_subtrees.py
```

Fixture: `READER` in `tests/unit/test_the_escape_reader_folds_finished_subtrees.py`, N finished `cc` children under one auth.

| shape | before | after |
|---|---|---|
| flat | 20,987 | 22,111 |
| live make (a live make between the children and the root) | 803,308 | 22,133 |
| parents (a shell per child, a ghost each) | 1,836,067 | 69,719 |
| sandboxes (an invocation per child) | 10,599,925 | 13,989 |

Re-run at the merged head by the integrator: flat 22,112, live make 22,139, parents 69,719, sandboxes 13,989 (a few
blocks move between runs). The guard's bound is 100,000 at 200,000 children and under 2x for 10x the children.

Flat 313,892 KiB RSS at `096c0fd03`, about 22k blocks.

## Breaker

One pass on the merged round head (`953e2d438`, sonnet, medium) found two failures and one suspect:

- High: the reader's `ghosts` and finished sandboxes grew without bound (the `parents` and `sandboxes` shapes above);
  fixed in `db8bb3498` (bounds the reader's ghosts, retires idle sandboxes).
- Medium: a pool started by a program that is not a make was worded as a make's; fixed in `81b6d2130`.
- The size cells the two fixes grew were adopted in `52025fb67`.

## Codex

Not asked at this close. The round PR asks Codex once when marked ready (`dev_codex_status.py --ask`).

## Lessons

1. The `UX-1565` track went past its Out of Scope into the saving bound (`UX-1566`): the opus and haiku verifiers both
   held on it, and the rework is the one the Outcome declares.

## Deviations and holds recorded in the rows

- `UX-1565`: held once by both verifiers; reworked.
- `UX-1538`: held once by both verifiers (witness, wiring, sizes).
- `UX-1556`: both verifiers passed it, but the haiku verifier found the Acceptance Test numbers (njb 3, samu 4, bgw 4)
  changed without a recorded deviation in the Outcome.

## Agents

Ledger rows: `docs/audits/agent-runs.md`, thirteen rows for round 189 (the closer is not in this table). Tokens,
wall and cost are derived by `dev_track_cost.py --ledger` from each run's transcript; `—` where the tool printed no dollar
figure (its note: a model with no row in PRICES). Effort is the `effort` each run's metadata records.

| role | model | effort | task | outcome | tokens | wall | cost |
|---|---|---|---|---|---|---|---|
| implementer | opus | high | UX-1556, UX-1549, UX-1565 | merged; held once by both verifiers on UX-1565, reworked; UX-1620 filed | 2476k | 430.7 m | — |
| implementer | opus | high | UX-1566, UX-1561 | merged; held twice (longest job to leaf, leaf clipped) | 295k | 81.4 m | $3.96 |
| implementer | sonnet | medium | UX-1538 | merged; held once (witness, wiring, sizes) | 110k | 40.2 m | $0.55 |
| verifier | sonnet | high | UX-1538 | HOLD | 85k | 15.9 m | $0.32 |
| verifier | haiku | high | UX-1538 | HOLD | 29k | 0.8 m | $0.01 |
| verifier | opus | high | UX-1566, UX-1561 | HOLD, HOLD | 184k | 32.8 m | — |
| verifier | haiku | high | UX-1566, UX-1561 | HOLD, HOLD | 62k | 3.2 m | $0.03 |
| verifier | opus | high | UX-1556, UX-1549, UX-1565 | UX-1556 PASS, UX-1549 PASS, UX-1565 HOLD | 341k | 38.8 m | $3.62 |
| verifier | haiku | high | UX-1556, UX-1549, UX-1565 | UX-1556 PASS, UX-1549 PASS, UX-1565 HOLD | 237k | 15.9 m | $0.32 |
| integrator | opus | high | round 189 integration | merged main and three tracks; README row, findings wording, closed chunk split, size adopt | 384k | 63.5 m | $3.36 |
| breaker | sonnet | medium | Breaker pass on round 189 diff | 2 found (High, Medium), 1 suspect | 53k | 2.1 m | $0.23 |
| implementer | opus | high | UX-1565, UX-1561 breaker fixes (resume) | both fixed on the branch | 384k | 20.7 m | $5.30 |
| integrator | sonnet | high | Finish main catch-up and gate | merged main 997f28a1; closed chunk back at 128 rows; size cells adopted | 63k | 3.9 m | $0.41 |
