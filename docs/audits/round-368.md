# Round 368 - the chapters of the page are questions with their answers

Run on 2026-12-31 on `claude/project-thread-ovhpst`, on top of round 363. The owner asked for the review once more on the new page, saw the
proposal on a real build, and chose all of it.

```text
closed        UX-4494 to UX-4499 (filed here, Medium)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was found

On a build of 131 elements the decision held two lists of the same elements in two orders. A chapter was a stack of heads with figures and often no
sentence. Three drawings showed little: nine bars mostly full or empty, a choice of fixes away from the plan it asks about, and a strip of ticks.

## What changed

- **One list of fixes** (`UX-4494`), each row with its own command; a step that runs no listed fix is a row of its own.
- **A block is one row** (`UX-4495`): its question and what this run says, with the figures under it.
- **The build is one split bar, the plan carries the boxes, durations are counted** (`UX-4496`).
- Three faults the review met: a still-open finding stood a word a line (`UX-4497`), a table's tools stood over each other (`UX-4498`), and the
  rail marked a neighbour near the foot of the page (`UX-4499`).

```text
131 elements built, px           before    after
landed, 1440                      2,434    2,443
landed, 390                       4,323    3,925
every chapter open, 1440         17,327    8,908
every chapter open, 390          26,701   13,935
```

Two limits went up: the page's own half of an export, 187,000 to 193,000 bytes, and the words of the 4,100-element class, 15,050 to 15,200. The landed
height went down, 3,600 to 2,800, and that class's opened height, 18,000 to 10,000.

## Checks

- **24 of 24 mutations red**, in the tasks' Outcomes.
- 457 test files that read the page ran before the pull request; 20 held the page as it was, and four of their reds were faults of the new one.
- Every new sentence was read against its field on two real builds and a generated one. Four said more than the field holds and were rewritten.
- The outside review found three more: one command on two rows, and two sentences wider than their figure. Each has a guard.
- Desktop, phone, dark, light and paper were looked at, and every entry of the rail was pressed.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-4494 to UX-4499 | six rows filed and closed | 840k | 321 | 94.3 m | $22.53 |
