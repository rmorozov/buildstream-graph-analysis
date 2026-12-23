# UX-2471: a closed chunk merges clean only where merge=union runs

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 237's verifier of UX-2413 | **Serves:** every lane that lands while another is open, and the steward | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_two_rounds_close_without_a_shared_line.py`, `tests/unit/test_the_closed_index_reads_as_one.py`

## Motivation

After UX-2413 the one file two lanes' closes both append to is the last `docs/backlog/scenarios/closed/NNNN.md` chunk.
Its clean merge rests on `.gitattributes`' `merge=union`: deleting that line reds
`test_two_rounds_close_without_a_shared_line.py` with `('237+238', 1, ['docs/backlog/scenarios/closed/0001.md'])`.
Whether GitHub's server-side merge and its mergeability check honour the built-in union driver is unmeasured; on
2026-10-01 two PRs appending at one closed table's end merged clean locally and GitHub still asked for a catch-up.
Second shape, measured 2026-12-20 catching round 237 up onto eb924277f: main moved UX-2334's row from `closed/0013.md`
into a new `closed/0014.md`; the union merge kept the base's 0013 row too, so UX-2334 stood in both chunks and
`test_every_scenario_has_exactly_one_row_across_the_two_files` redded. Union cannot express a move between chunks.

## Decomposition

surfaces: `.gitattributes`, `tools/dev_close_task.py` (`_close_one`, `closed_files`), the closed chunks
guards: two pull requests each closing a row, opened against one main
gap: the walk proves a local merge; the steward merges on GitHub
track: judgement

## Required Fix

Measure it on GitHub: two draft pull requests that each append one closed row to the same chunk, and whether the second
reads mergeable after the first lands. If it does not, closed rows move to per-round files like the runs fragments.

## Out of Scope

The registers UX-2413 builds; the closed rows' format.

## Acceptance Test

The two-PR reading is pasted (the `mergeable` field of the second after the first merges); if it is a conflict, the
walk gains a step that reds on a shared closed chunk with the union line removed and greens after the fix.

## Decision

One file per closed row, `closed/UX-NNNN.md`, not one per round: `--move` knows the id and not the round, and a file that
names one row can be neither shared by two lanes nor split between two chunks. The fourteen chunks stay as they are.
A release cut folds the files into the next chunk (`--fold`): its marker is a count, and files sort by id, so a lower id
closed after the cut would move the count onto other rows (Codex on PR 469).

## Outcome

PR 467 closes one row on 443a2e8d1. Main had since closed 16 in the same chunk, `closed/0014.md`:

```text
git merge-tree --write-tree HEAD origin/main                                   exit 0, merged by union
the same two trees, the closed chunks set to merge=text                        CONFLICT in closed/0014.md, and nowhere else
gh api repos/.../pulls/467 --jq '[.mergeable, .mergeable_state]'               [false, "dirty"]
```

GitHub does not run the union driver. The walk now carries no `.gitattributes`, so its merges are GitHub's.

| mutation | reddened |
|---|---|
| `--move` appends to the last chunk again | 6 of 24: the walk conflicts in `closed/0001.md` |
| `--fold` leaves the rows in their files | 1 of 9: the row stays in its file |
| the newest marker counts one row more than the chunks hold | 1 of 9: 1756 against 1755 |

**Not covered:** a pull request opened before this one that closes a row in `closed/0014.md` still needs its catch-up; the
union line stays for those, and a row it leaves in the chunk is read as before: nothing has to be converted. `bookkeeping.md` carries the same attribute and was last written in round 169.
