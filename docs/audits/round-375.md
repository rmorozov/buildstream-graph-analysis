# Round 375 - findings with their question, the graph drawn, one list on trust

Run on 2026-12-31 on `claude/project-thread-ovhpst`, on top of round 374. The owner asked for the review once more on the new page, saw the
proposal on a real build, and chose all of it.

```text
closed        UX-4633 to UX-4635 (filed here, Medium)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was found

The page told each subject in two places. Its 26 findings stood in five topics of the first chapter, and the chapters that ask about the time, the cores
and the graph did not name them. The graph was seven figures, and its depth was 70 levels in one place and 84 in two others. Whether to believe the
report was spread over three chapters.

## What changed

- **Findings stand with the question they answer** (`UX-4633`): one row a chapter, worst first; a shut chapter says how many and how grave.
- **The graph is drawn** (`UX-4634`): a bar a level, what this run built, where the critical path stands, and one count of its depth. `graph_metrics` counts
  build dependencies alone, 2,292 of 2,542, and now says so.
- **One list says what was checked** (`UX-4635`), with a mark a row and each reason for doubt. The chapter that said which run this is joined it.

```text
fdsdk@798668ba, px                       before    after
as it lands, 1200                         2,289    1,945
as it lands, 390                          3,884    3,137
every chapter open, 1200                  6,338    6,260
every chapter open, 390                  10,409    9,975
```

How: `python3 -m tools.bga_view RUN --export page.html` on round 374's page and on this change, then
`PYTHONPATH=. python3 docs/audits/data/round-371/page_heights.py page.html`. The build is `fdsdk@798668ba` of round 352, 131 elements built.

One limit went up: the page's own half of an export, 218,000 to 223,000 bytes (221,449 read). The largest page
was over its 15,500 words twice, so twelve descriptions of the contract say it in fewer; it now reads 15,463.

The round's rows took the count to 27 since review 77, past the bound of 25, so [review 78](architecture-review.md) rides this pull request: seven
sentences of the guides still placed parts of the page where rounds 370 to 375 had moved them from.

## What each new sentence rests on

A review of the pull request found three sentences that said more than the record holds, so every one the round added or reworded was read
against its field.

| sentence | field | when it is partial, missing or zero |
|---|---|---|
| All N recorded tasks were timed; the chapter's *every recorded task* | `task_coverage`, `task_count` | the share; no row when missing. A task whose span was lost is in neither, so it says *recorded* (was *built element*) |
| BuildStream's own clock never reads longer | `timestamp_agreement` | *on the N compared* below all tasks (was unsaid); nothing when none was compared |
| CPU was read for N% of recorded processes | `cpu_time` | the share, a warning under 90%. A process the hook never saw is in neither, so it says *recorded* (was unsaid) |
| Nothing was read inside the elements | no `cpu_time`, no `plane2_coverage` | is that case |
| The records agree with each other, N of N checks passed | `hard_gates`, `violations` | a check that failed or a contradiction turns it. The run id check passes with no id, so the row adds *no run id to compare* (was unsaid) |
| The machine did not fit the work | `violations`, five kinds | no row at zero. Said *the records stay sound* beside records that contradict; now only counts |
| N tasks failed | `failed_task_count` | no row at zero. Said what depends on them *was not built*, false after a retry; now *may be missing* |
| The build did not finish | `violations`, `build_failed` | no row when absent |
| It was not a full build | `run_mode`, `critical_path_cached` | *unknown* was unsaid; now *not recorded* |
| N elements in N levels, the critical path on N of them | `unweighted_depth`, `critical_path_detail` | the general sentence with no depths; no path clause at zero |
| N built | `task_durations_us`, kind `BUILD` | a fetched, failed or cut build is not counted (failed and cut were) |
| N with no finished build recorded | the levels less those | was *not built in this run*, which a lost span does not show |
| N findings, and the worst | `findings` | no line at zero |
| The most elements at one depth (`max_parallelism`) | the widest level | was *could run at once*, which the widest level only bounds from below |

## Checks

- **42 of 42 mutations red**, in the tasks' Outcomes. Three passed the first form: no build of the guard met what two broke, and it counted folds for the third.
- The 420 files that draw the page: 12,275 passed, 91 skipped. 2 cases and one fixture still held the old words and the old list, and pass now.
- Desktop, phone, dark, light and a build with one plane were looked at.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-4633 to UX-4635 | three rows filed and closed | 696k | 235 | 100.1 m | $15.81 |
