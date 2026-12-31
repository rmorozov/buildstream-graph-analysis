# Round 371 - one list of elements, each question once, and the path to scale

Run on 2026-12-31 on `claude/project-thread-ovhpst`, on top of round 368. The owner asked for the review once more on the new page, saw the
proposal on a real build, and chose all of it.

```text
closed        UX-4620 to UX-4623 (filed here, Medium)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was found

On a build of 131 elements each element stood twice, in a table and in a list of cards under it. A card opened on up to 39 figures and ended on its
advice. With every chapter open the page asked 45 questions, several of them parts of another. The critical path was drawn longest first, with
bars that said nothing of when.

## What changed

- **One list of elements** (`UX-4620`): an element opens inside its table, which says what stands out of it.
- **A card starts with what is wrong** (`UX-4621`), then six figures, its buttons, and folds for the rest.
- **Each question once** (`UX-4622`): its parts stand under it, and the searches of a chapter that found nothing are one line.
- **The foot and the path** (`UX-4623`): a shut chapter is one row with an answer, the path is in the order it ran and to scale, and an hour is
  said in hours.

```text
fdsdk@798668ba, px               before    after
landed, 1200                      2,431    2,298
landed, 390                       3,956    3,792
every chapter open, 1200          9,413    7,323
every chapter open, 390          14,346   11,529
rows with every chapter open         59       37
```

How: `python3 -m tools.bga_view RUN --export page.html` on `4efc7360c` and on this change, then
`PYTHONPATH=. python3 docs/audits/data/round-371/page_heights.py page.html`. The build is `fdsdk@798668ba` of round 352, 131 elements built.

Two limits went up: the page's own half of an export, 193,000 to 203,000 bytes, and the words of the 4,100-element class, 15,200 to 15,500. The
50-element class's opened height went down, 15,000 to 8,000.

## Checks

- **20 of 20 mutations red**, in the tasks' Outcomes. One passed a guard that read a field the page does not carry; the guard now reads the right one.
- 343 test files that read the page ran before the pull request. Most of their reds held the page as it was; ten were faults of the new one.
- Desktop, phone, dark, light and paper were looked at, and a link, Back, Forward, Expand all and Focus were tried with a card open.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-4620 to UX-4623 | four rows filed and closed | 1248k | 303 | 73.6 m | $23.35 |
