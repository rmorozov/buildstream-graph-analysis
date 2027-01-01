# Round 379 - the new report page: this build, one recipe, all builds

Run on 2026-12-31 on `claude/project-thread-ovhpst`, on top of round 375. The owner walked a mockup of the whole page on a real build and chose all
of it: one look, the report, a page for one recipe and a page for all builds.

```text
closed        UX-4650 to UX-4665 (filed here, Medium)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was found

Nine rounds each redrew three places of the page, and the same places came back: findings and element cards were drawn four times each. A question of
the page stood in up to six files, so two people could not change two questions at once.

## What changed

- **Each part of the page is a module of its own** (`UX-4650`), no part imports another, and a row is one of a few shared shapes (`UX-4651`).
- **One look** (`UX-4652`): cards on a grey ground, one accent, words before marks. The styles are packed, which took 41,000 bytes off the page.
- **A trial answers for the build on screen** (`UX-4653`); with an older build open it had answered for the newest.
- **The first screen** (`UX-4654`, `UX-4655`): the header says which build and holds the search and one menu, the side list is the questions, 258 words to 28.
- **The elements** (`UX-4656`, `UX-4657`): "what if I change it" is asked where an element is opened or picked, in place of three boxes.
- **Time, machine, trust** (`UX-4658` to `UX-4660`): each question once, its findings under it, every figure in one list.
- **Builds beside this one** (`UX-4661`, `UX-4662`) are rows, and a build that made what was already there says so.
- **All builds have a page** (`UX-4663`): how long a build takes by machine, how many machines a day needs, what a year of changes cost.
- **One recipe has a page** (`UX-4664`, `UX-4665`): its work by kind with a slider each, answered by `bga whatif --left KIND=SHARE`, and what the build becomes.

```text
fdsdk@798668ba, px                       before    after
as it lands, 1200                         1,945    1,969
as it lands, 390                          3,137    2,596
every chapter open, 1200                  6,303    4,447
every chapter open, 390                  10,022    6,635
page half of the export, bytes          221,449  193,921
```

How: `python3 -m tools.bga_view RUN --export page.html` on `eb0b996be` and on this change, then
`PYTHONPATH=. python3 docs/audits/data/round-371/page_heights.py page.html`. The build is `fdsdk@798668ba` of round 352, 131 elements built.

## The limits

| limit | before | now | read |
|---|---|---|---|
| page half, bytes | 223,000 | 203,000 | 193,921 |
| words, 50 / 4,100 elements | 14,400 / 15,500 | 10,900 / 11,000 | 9,901 / 10,147 |
| controls | 908 / 1,235 | 620 / 650 | 559 / 597 |
| nodes | 7,900 / 8,750 | 5,250 / 5,500 | 4,754 / 4,966 |
| every chapter open, px | 8,000 / 10,000 | 5,300 / 5,000 | 4,623 / 4,346 |
| the recipe page: px, words, controls, nodes | none | 2,500, 1,500, 150, 1,500 | 2,344, 466, 71, 356 |
| the all-builds page, shut: the same | none | 2,000, 1,500, 100, 1,500 | 1,220, 775, 36, 604 |

Pointer travel was recorded again, on both pages at 1,440 and 390 px. At 1,440 px the longest journey halves on the small page (J3 17.41 to 8.42 bits, 5,755
to 2,939 px of wheel) and J2 falls by two fifths on both. On a phone two journeys of the large page need more aim and less scrolling: J1 2.41 to 4.35 bits and
616 px to none, J3 4.12 to 10.57 bits and 12,610 to 4,511 px. J2 there scrolls 634 px where it scrolled none. The check that a page holds at least so many different texts
became one that every finding and figure can be reached, since the page repeats itself less on purpose.

A page with every fold open is 45,107 px, against 63,606; the plan's 20,000 was not reached, because the list of every figure is in it.

## The walk

The joined page was walked on a store of 126 builds. It found seven faults no guard had: `+1798.3%` for a build after a much shorter one, raw backticks in
a message, words wrapped beside an empty column, the all-builds page without cards and with a gap in an opened one, two weights of question, and a
recipe that waited longer than it ran, since the wait adds up over its programs. A CI run found the eighth, an empty section that did not say so.

## Checks

- **83 mutations red**, in the tasks' Outcomes.
- The outside review found two faults in the recipe's trials: CPU that no program reported was taken for the kinds of work that were read, and a report that
  cannot tell its elements apart was believed. Both refuse or keep the unseen part now. A second pass found that a packed report
  opened no JSON, and that a copy the browser refused read *Copied*; the command is shown to copy by hand now.
  A third found that a need moved to runtime no longer held up whoever builds on its needer, 40 s where 60 s is right; `--drop-edge` alone had it right.
  A fourth found a wait for a core, read for some processes, drawn beside the CPU of all. Every sum, share and bar of the three pages was read for that then, in the table below.
  A fifth found *no number keeps up* where the search for machines had stopped at 500. Every sentence drawn from an empty or a capped answer was read then: seven
  more said more than was looked at, such as *No source is taken by two elements* where some were not read, and *4 more* of a list that ends at five.
- The 397 files that draw the page, joined, in the font CI draws in: 6,473 passed, 89 skipped, none failed.
- Desktop, phone, dark and light were looked at, on all three pages.

## What each figure covers

Every figure of the three pages that adds, divides or draws two measured ones. *Before* is `c75a91b8e`.

| figure | one side covers | the other covers | where they differ the page said | says now |
|---|---|---|---|---|
| ran and waited for a core, by element | processes whose wait was read | all measured processes | nothing | the CPU of the same processes, and *read for 2 of 40* |
| elements that waited for a core | elements with a wait read | elements with CPU | nothing | how many were not read |
| a recipe's wait for a core | processes whose wait was read | its processes | nothing | *2 of its 8 processes waited* |
| the recipe map's wait | the same | the same | nothing | not drawn where fewer than half were read |
| the middle recipe | recipes whose programs were read | all recipes | *of this build* | *of the recipes whose programs were read* |
| a program's part of an element | CPU read by program | the element's CPU | *of its CPU* | *of its measured CPU* |
| a core stood idle, overcommitted | the time sampled | the build | *of the build* | *of the sampled build* |
| the memory builders need | elements with a peak read | elements built | only where it did not fit | always from how many |
| a release's middle and longest | its newest 20 builds | all its builds | the count of all | *the newest 20 of 30* |
| the newest build's cache share | builds with a reading | builds | nothing | *with a reading* |
| a cause of rebuilds, in hours | elements with a length | rebuilds | *0 s* where none was known | *not known* |
| what a move spares, in hours | elements with a length | rebuilds | nothing | that only those are in it |
| CPU by program, by kind of work | CPU of measured processes | the same; unseen CPU stays apart | the processes not read | unchanged |
| hours of a year, output that was there already | elements timed, compared | rebuilds | the share, the count | unchanged |
| path, steps of length, cache, slots, sweep, trials | one population | the same | nothing to say | unchanged |

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-4650 to UX-4665 | the shared shapes, the joins, the walk | 1539k | 610 | 371.2 m | $37.83 |

Four more sessions wrote the parts, each on a branch of its own; their transcripts are not on this machine, so their cost is not in the table.
