# Round 325 - the Lows are one list, and the old rows are read again

Run on 2026-12-26 on `claude/project-thread-jr86y1`, base main `e9256cf33`. Ruslan asked to clean the backlog up before the next feedback from his project, and that
Lows be cheap to triage, with repeated and related ones raised. No behaviour changed: `bga doctor --jobserver` names the open row of three hazards where it named a closed one.

```text
closed        UX-3751 (dev_lows.py, one list by part and effect); 21 rows that no longer happen; 113 rows joined into a row for their cause
filed         UX-3760..UX-3779, each the common cause of a group
raised        UX-3121, UX-3293, UX-3541 to Medium; UX-3777 is High: two wrong answers of `compare` on ordinary pairs
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed); 226 open before, 111 after
```

Documentation review 70 ran here, because the closes passed its bound: `different work` had a second cause that five pages did not name.

A joined row is not a fixed one. It is closed so that its cause is planned once; its file keeps the case, and the row it joined links to it.

## No longer happens

`UX-1612`, `UX-1726`, `UX-1728`, `UX-1741`, `UX-1744`, `UX-1745`, `UX-1749`, `UX-1824`, `UX-1845`, `UX-1913`, `UX-1914`, `UX-1915`, `UX-1916`, `UX-1917`, `UX-1918`, `UX-1935`, `UX-1940`, `UX-1943`, `UX-1971`, `UX-2000`, `UX-2080`.

Each file has the reading. For `UX-1845`, `UX-1915`, `UX-1918` and `UX-2000` there is no positive control: the first three were faults of a branch that never
merged, and `UX-2000` read the same at its filing commit, so its count was of hidden nodes.

## Read again and still open

`Ordinary` says whether a normal build with common tools can meet it.

| row | priority | read again | ordinary | cause |
|---|---|---|---|---|
| `UX-1014` | High | stands-read | yes | builders-and-auto default read on too few shapes and hosts |
| `UX-1259` | Medium | stands-read | rare | host-core cap ignores measured idle CPU; owner has not decided |
| `UX-1280` | High | stands-read | rare | builders-and-auto default read on too few shapes and hosts |
| `UX-1281` | Medium | stands-read | no | probe leg writes notices only at exit and overruns runner |
| `UX-1383` | Medium | stands (lock arrived by itself; its CI run was red) | no | dependabot edits pyproject only, lock left stale |
| `UX-1405` | High | not-run | yes | replay contention correction lacks a matched-host field reading |
| `UX-1653` | Medium | stands-read | no | DTLTO owner LLVM arm never measured |
| `UX-1680` | Medium | stands | rare | analyze does not attach a published native-report.json |
| `UX-1683` | Medium | stands | rare | spine truncates cmdline at 4095 bytes without marking it |
| `UX-1770` | Medium | stands-read | no | no job re-derives a report from a kept artifact |
| `UX-1805` | Medium | stands-read | yes | no per-element table of opened source subtrees |
| `UX-1809` | Medium | stands-read | yes | dependency opens are not split by test and build phase |
| `UX-1810` | Low | stands-read | yes | tests-on and tests-off builds of one component unpaired |
| `UX-1811` | Low | stands-read | rare | pipeline tax not fitted against closure size |
| `UX-1816` | Medium | stands-read | rare | nothing compares strict and non-strict builds of one commit |
| `UX-1830` | Low | stands | no | env check treats a worktree as a repointed install |
| `UX-1844` | Medium | stands | rare | MAKEFLAGS= override hides the pool's auth from sub-makes |
| `UX-1848` | Medium | stands | rare | unread width; only the gate holds it (bga_make_mf reader) |
| `UX-1881` | Medium | stands | rare | signal lands between a token move and its booking |
| `UX-1920` | Medium | stands | no | no /proc hides a zombie leader from owner test |
| `UX-2009` | Medium | not-run | rare | auto pool sits short and narrows starve the critical giant |
| `UX-2044` | Medium | stands | yes | re-exec'd 4.3 make has no pool identity to bind to |
| `UX-2050` | Low | stands | rare | sandbox sum counts two clients and merges unkeyed sandboxes |
| `UX-2140` | High | not-run | yes | pool withdrew for load it does not own |
| `UX-2142` | Low | stands-read | rare | grants unranked between token clients without a plan |
| `UX-2143` | Medium | stands-read | rare | unsettled peak holds every add |
| `UX-2180` | Medium | stands | rare | tick rows carry no capacity |

`UX-1361`, `UX-1437`, `UX-1438`, `UX-1858` and `UX-2042` belong to another thread and were not read.

## Worth knowing

- `UX-1844` does not end with the gate: `$(MAKE) -j6` under `MAKEFLAGS=-j3` ran 6 jobs over a pool of 4 with the gate loaded, on 4.2.1, 4.3 and 4.4.1. Its note of
  2026-12-25 said that only sandboxes without the gate are left.
- `MAKEFLAGS?=-j8` on the command line ends make 4.4.1 with a segmentation fault under any FIFO pool, with no wrapper too: GNU make's own.
- Of the ten rows about a width that the wrapper misreads, the gate holds every one but `UX-1844`; `UX-2042` will delete the reader.

## Agents

Six `researcher` runs read the rows in worktrees of `e9256cf33`; the session grouped, decided and wrote. Their costs:

| round | agent | model | task | tokens (fresh: input + cache creation, `UX-710`) | tool calls | wall | cost | outcome | what cost the most / what went wrong |
|---|---|---|---|---|---|---|---|---|---|
| 325 | researcher | sonnet-5-6 | UX-3751 | 120k | 35 | 42.2 m | $0.76 | Re-test old docs and guard rows | rebuilding reproductions whose scripts live outside the tree |
| 325 | researcher | sonnet-5-6 | UX-3751 | 156k | 36 | 39.1 m | $0.94 | Re-test old pool ledger rows | rebuilding reproductions whose scripts live outside the tree |
| 325 | researcher | sonnet-5-6 | UX-3751 | 166k | 49 | 47.5 m | $1.22 | Re-test old hook and tracer rows | rebuilding reproductions whose scripts live outside the tree |
| 325 | researcher | sonnet-5-6 | UX-3751 | 77k | 19 | 36.2 m | $0.41 | Re-test old analysis and capture rows | rebuilding reproductions whose scripts live outside the tree |
| 325 | researcher | sonnet-5-6 | UX-3751 | 186k | 39 | 40.3 m | $1.19 | Re-test old wrapper and gate rows | rebuilding reproductions whose scripts live outside the tree |
| 325 | researcher | sonnet-5-6 | UX-3751 | 157k | 39 | 42.8 m | $1.06 | Re-test old make-flag rows | rebuilding reproductions whose scripts live outside the tree |
| 325 | session | opus-5-6 | UX-3751 | 336k | 62 | 24.9 m | $6.12 | one list of Lows; 226 open rows to 111 | deciding which rows share a cause |
