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

One limit went up: the page's own half of an export, 218,000 to 223,000 bytes (220,854 read). The largest page
was 79 words over its 15,500, so eight descriptions of the contract say the same in fewer words.

## Checks

- **35 of 35 mutations red**, in the tasks' Outcomes. Three passed the first form: no build of the guard met what two broke, and it counted folds for the third.
- The 420 files that draw the page: 12,275 passed, 91 skipped. 2 cases and one fixture still held the old words and the old list, and pass now.
- Desktop, phone, dark, light and a build with one plane were looked at.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-4633 to UX-4635 | three rows filed and closed | 696k | 235 | 100.1 m | $15.81 |
