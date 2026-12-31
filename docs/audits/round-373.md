# Round 373 - elements by what a fix saves, a box for one change, a verdict on the machine

Run on 2026-12-31 on `claude/project-thread-ovhpst`, on top of round 372. The owner asked for the review once more on the new page, saw the
proposal on a real build, and chose all of it.

```text
closed        UX-4627 to UX-4629 (filed here, Medium)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was found

Three chapters asked a question and did not answer it. *Which element should I look at?* listed the longest elements, and on a build of 131 elements
six of the first ten were off the critical path, so that a fix there saves nothing. *What if I change this?* gave a command to copy, where the page
held the reach of every element. *Was the machine used well?* read two shares and left the reader to judge them.

## What changed

- **Elements by what a fix saves** (`UX-4627`): the savings order the table where the critical path sets the length, and its controls are one line.
- **A box for one change** (`UX-4628`): an element's name in, how many others rebuild and their measured work out; a link keeps the name.
- **A verdict on the machine** (`UX-4629`): yes, mostly or no first, then the cores over time, with what repeats them in one line.

```text
fdsdk@798668ba, px                       before    after
over the first element's row, 1200          310      134
over the first element's row, 390           489      212
every chapter open, 1200                  6,621    6,290
every chapter open, 390                  10,694   10,200
```

How: `python3 -m tools.bga_view RUN --export page.html` on round 372's page and on this change, then
`PYTHONPATH=. python3 docs/audits/data/round-371/page_heights.py page.html`. The build is `fdsdk@798668ba` of round 352, 131 elements built.

One limit went up: the page's own half of an export, 208,000 to 213,000 bytes (212,699 read).

## Checks

- **26 of 26 mutations red**, in the tasks' Outcomes. Review of the pull request found three faults: a build with no shared source had no page, an element
  past the 64 that `bga` prices read as saving nothing, and traffic both ways was said as written to swap. Two passed the first form of their guard, which read only the rows a cut table draws.
- 397 test files that read the page ran before the pull request, and 38 of their cases held the page as it was or a count in the guides. The faults of
  the new page were 5 px of sideways room on a phone, tools that no longer stayed in view, a box that took another block's look, and paper that did not
  say which element its answer was about.
- Desktop, phone, dark and paper were looked at, and a link, the pager and the filter were tried.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-4627 to UX-4629 | three rows filed and closed | 583k | 186 | 60.3 m | $11.82 |
