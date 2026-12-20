# UX-2413: lanes collide on six registers each of them appends to

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the workflow review of 2026-12-19 and its advisor pass (Ruslan's thread "Review agentic workflow cost and speed"; doc https://claude.ai/artifact/4Tzjvg2kazhEvMBWofGuou) | **Serves:** every lane that lands while another is open, and the steward | **Topic:** guards | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** test_two_rounds_close_without_a_shared_line.py

## Motivation

Re-running `git merge-tree --write-tree --name-only` on the catch-up merges of 2026-12-06 to 2026-12-19: 11 of 19
conflict, on 41 paths (by subject match); by first-parent the advisor counts 15 of 24, on 52 paths, 42 of them these six:

| path | conflicts (of 11) |
|---|---|
| `docs/backlog/scenarios/README.md` | 6 |
| `tests/quality_reference.json` | 5 |
| `docs/audits/round-register.md` | 5 |
| `docs/audits/directions-history.md` | 5 |
| `docs/audits/agent-runs.md` | 5 |
| `docs/audits/README.md` | 5 |

It was 40 of 47 paths on 2026-09-23 (`UX-997`). Each conflicted catch-up is a resolution plus one more CI cycle.

## Decomposition

surfaces: `tools/dev_close_task.py` (the index and the registers it derives), `tools/dev_track_cost.py --ledger`, `tools/dev_sizes.py`, the closer's brief, the six files above
guards: two branches each closing a round, merged in either order
gap: every lane appends to the same six files
track: judgement

## Required Fix

A lane writes only files of its own round (its task files, its round document, one runs fragment); the six registers
are derived from those, at merge or on main, never edited on a lane branch. The architect decides per register whether
it is derived in the tree or published to `records`.

## Decision

Route:     A lane writes only its own round's files; each register stops being committed or freezes at round 236. (1) `scenarios/README.md` loses its open table: `dev_close_task.py --index` builds it from the task-file headers, CI publishes a copy to records. (2) `round-register.md`, already derived, is untracked and gains the round document's H1 and a link column; CI publishes it to records. (3) `directions-history.md`'s history table and (4) `audits/README.md`'s round list freeze at 236; (2) takes over both. (5) `agent-runs.md` freezes at 236; new rows go to `docs/audits/runs/round-N.md`, read through one loader, and the committed row-count sentence goes. (6) `tests/quality_reference.json` is deferred to its own row.
Rejected:  `merge=union` (README and the ledger tail delete and rewrite lines, so union revives swept rows, round 149) | custom `merge=` drivers (GitHub's server-side merge and mergeability check never run them) | a bot committing the derived output to main (`dev_records.py` never pushes to main; a bot commit races lanes) | splitting the legacy ledger into per-round files (~200 files, no gain)
Files:     tools/dev_close_task.py, dev_impact.py, dev_area_pages.py, dev_records.py, dev_track_cost.py, dev_process_bands.py, dev_retro.py, dev_round_register.py; .github/workflows/ci.yml (area-pages-publish); .gitignore; the six data files; .claude/agents/closer.md; fixing guide §7a; CLAUDE.md; the tests reading the six
Size:      about 830 lines written, 300 deleted, beside the 246 README table lines
Guard:     test_two_rounds_close_without_a_shared_line.py: (a) two scratch branches each run the closer recipe (close adjacent rows, file one row, write round-N.md, append a runs fragment) and merge in both orders with no conflict, `--check` clean; (b) round-register.md untracked, README holds no `| UX-` row, the three frozen files hold no round above 236
Mutation:  `append_row` back to agent-runs.md (walk reds) | `git add -f docs/audits/round-register.md` ((b) reds) | a round-237 row in directions-history.md ((b) reds) | `--move` deleting a README row again (walk reds)
Class:     optimization: by first parent 15 of 24 catch-ups conflicted on 52 paths, 42 of them these six; the five built here are 31 of the 42.
Retire:    TestTwoClosesMergeCleanly (a subset of the new walk); the agent-runs count claim; round-register's committed-equals-derived claim; the >= 237 half of test_the_round_history_names_every_audit; the status/priority table-vs-file checks (the table is the files)
Invariant: none (no process-shared state); under merge, ledger rows = rows(A) ∪ rows(B) and index = f(task files), walked in both orders
Proof:     none (not systems code); a round number belongs to the lane its brief assigned, and two lanes given one N collide add/add on round-N.md, the right red
Split:     track 1 agent-runs fragments then the round register; track 2 the open index, parallel; then the session: the walk, closer.md, fixing guide, CLAUDE.md. `sonnet` at `high`.
Question:  UX-1000 — the open index and the round register leave main's tree (records copies on GitHub, `--index` locally). Put to Ruslan 2026-12-20; the session builds it meanwhile.

## Out of Scope

Code conflicts; `tests/quality_baseline.json`; what each register is read for (ask before deleting one, `UX-1000`).

## Acceptance Test

Two scratch branches that each close a different round merge in both orders with no conflict and
`dev_close_task.py --check` clean; a lane-branch edit to a derived register reds a guard.

## Outcome

A lane writes only its own round's files. `docs/backlog/scenarios/README.md` lost its 230-row open table
(`dev_close_task.py --index` derives it from the headers; `--move` touches no index line); `round-register.md` is
untracked and gains the round document's H1 and a link; `agent-runs.md`, `directions-history.md`'s history and
`docs/audits/README.md`'s round list froze at 236; new run rows go to `docs/audits/runs/round-N.md` through one loader
(`dev_process_bands.ledger_runs`). CI's `area-pages-publish` writes `open-index.md` and `round-register.md` to
records (`PAGE_HOMES`), checked on a depth-1 clone into a local bare remote.

### The gap and the close, measured (container)

| reading | before (main 5e09bdf53) | after |
|---|---|---|
| catch-ups conflicting on these registers, 2026-12-06..19 (first parent) | 31 of 52 paths in the five built here | the walk: 0 |
| `test_two_rounds_close_without_a_shared_line.py`, both merge orders, `--check` on each | README and ledger tail conflict (`test_the_walk_sees_an_index_row_deleted`) | 16 passed |
| `--index` against the deleted table | — | 230 ids equal; title, topic, priority, status equal; 27 Serves cells now the header's text; sorted by id |
| `dev_close_task.py --check` | 0 problems | 0 problems over 11 properties |

### Mutations verified red and reverted

| # | mutation | reddened |
|---|---|---|
| M1 | `append_row` back to `agent-runs.md` | 2 |
| M2 | `git add -f docs/audits/round-register.md` | 1 |
| M3 | a round-237 row in `directions-history.md` | 1 |
| M4 | a round-237 link in the audits README | 1 |
| M5 | a round-237 row in `agent-runs.md` | 1 |
| M6 | the register's `.gitignore` line removed | 1 |
| M7 | `_close_one` deletes its README row again | 4 |
| M8 | `--index` in reverse order / status word dropped / closed ids listed | 3 / 1 / 4 |
| M9 | the area-pages job writes the register elsewhere | 1 |

### Deviation from the Required Fix

`tests/quality_reference.json` is deferred to `UX-2470`, as the Decision says. The walk's clean merge of the closed
chunk rests on `.gitattributes`' `merge=union` (deleting it reds the walk); whether GitHub's server merge runs it is
unmeasured, filed as `UX-2471`. Edits to a pre-237 row of a frozen file are not caught; the guard holds new rounds.
Ruslan's call on the README table (UX-1000) was asked on 2026-12-20; the table is built out meanwhile.
