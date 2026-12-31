# Round 372 - one plan at the top, findings in topics, a shorter time chapter

Run on 2026-12-31 on `claude/project-thread-ovhpst`, on top of round 371. The owner asked for the review once more on the new page, saw the
proposal on a real build, and chose all of it.

```text
closed        UX-4624 to UX-4626 (filed here, Medium)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was found

On a build of 131 elements the page had two lists of what to fix, with three and five elements, two of them in both. A dependency worth 11.6
minutes, twice the best fix, was a line of text under the first list. Of 26 findings five were open and 21 stood behind a line that counted
severities. The time chapter opened on a bar that was 99.4% one colour, with seven small lines under its drawings.

## What changed

- **One plan** (`UX-4624`): the dependency is asked first, with its saving and its command, then the fixes with a box each and the length left after them.
- **Five topics** (`UX-4625`): each a row with its gravest severity, its first finding and its count.
- **A shorter time chapter** (`UX-4626`): the bar is a sentence, and the figures and tables behind the path are one line.

```text
fdsdk@798668ba, px               before    after
landed, 1200                      2,298    2,323
landed, 390                       3,792    3,990
every chapter open, 1200          7,323    6,621
every chapter open, 390          11,529   10,694
rows with every chapter open         37       30
```

How: `python3 -m tools.bga_view RUN --export page.html` on round 371's page and on this change, then
`PYTHONPATH=. python3 docs/audits/data/round-371/page_heights.py page.html`. The build is `fdsdk@798668ba` of round 352, 131 elements built.

One limit went up: the page's own half of an export, 203,000 to 208,000 bytes (207,241 read).

## Checks

- **23 of 23 mutations red**, in the tasks' Outcomes. Two passed the first form of their guard, which asked whether a section was visible and not
  what it holds, or read no column on paper; the guards now read both.
- 397 test files that read the page ran before the pull request. Most of their reds held the page as it was. The faults of the new one were too much
  bold text, Expand all passing the topics by, a table cut and a plan without its bars on paper, and Back from Focus landing 26 px off.
- Desktop, phone, dark, light and paper were looked at, and a link, Back, Forward, Expand all and Focus were tried.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-4624 to UX-4626 | three rows filed and closed | 940k | 331 | 124.1 m | $22.88 |
