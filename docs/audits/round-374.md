# Round 374 - why each fix is slow, the CPU by program, where an element's time went

Run on 2026-12-31 on `claude/project-thread-ovhpst`, on top of round 373. The owner asked for the review once more on the new page, saw the
proposal on a real build, and chose all of it.

```text
closed        UX-4630 to UX-4632 (filed here, Medium)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was found

The page said what to fix and not why it was slow. The plan named six elements and gave no reason for any. The CPU, 5.8 hours of it on a build of 131
elements, was a line that named *lto1* and a table of 3,628 rows. An opened element gave two sentences of advice, the titles of three findings, six
figures and four folds; what it had spent its time on was in the third fold.

## What changed

- **Each fix says why it is slow** (`UX-4630`): what the element took, the program that took most of its CPU, and the cores it kept busy where that was
  under half of its share. What stood under the list is one line.
- **The CPU by program** (`UX-4631`): six programs in plain words and the others, with the element that spent most of each. The spread of durations is a row.
- **An opened element says where its time went** (`UX-4632`): what it ran and waited for a core, its four costliest programs, one line of figures, two folds.

```text
fdsdk@798668ba, px                       before    after
as it lands, 1200                         2,323    2,289
as it lands, 390                          3,990    3,884
every chapter open, 1200                  6,266    6,338
every chapter open, 390                  10,176   10,409
```

How: `python3 -m tools.bga_view RUN --export page.html` on round 373's page and on this change, then
`PYTHONPATH=. python3 docs/audits/data/round-371/page_heights.py page.html`. The build is `fdsdk@798668ba` of round 352, 131 elements built. With every
chapter open the page is longer: a drawing of the CPU stands where one line did.

One limit went up: the page's own half of an export, 213,000 to 218,000 bytes (216,144 read).

## Checks

- **30 of 30 mutations red**, in the tasks' Outcomes. Two passed the first form, one of them because the change it made reached nothing.
- 419 test files that read the page ran before the pull request: 23 of 12,315 cases failed. Two of them were this round's missing records. One was a fault
  of the page: the program names of an opened element were bold beside a bold label, which is over the budget of emphasis. The rest held the page as it was:
  the older card's folds, its advice in words, and a page long enough to scroll past a landing.
- Desktop, phone, dark and paper were looked at.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-4630 to UX-4632 | three rows filed and closed | 579k | 223 | 72.8 m | $13.18 |
