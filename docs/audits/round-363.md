# Round 363 - the two-plane page says each thing once

Run on 2026-12-30 on `claude/project-thread-ovhpst`, on top of round 362. The owner asked for the same review once more on the new page, saw
the proposal on a real build, and chose all of it.

```text
closed        UX-4490, UX-4491, UX-4492 (filed here, Medium)
unused        UX-4494 to UX-4499
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was found

On a build of 131 elements the fixes were listed four times and the critical path twice, 13 findings stood open, a table opened on 40 rows,
and each of 56 section heads carried up to four bordered boxes, in three rows on a phone.

## What changed

- **A section that repeats what stands above it is one line** (`UX-4490`), and five findings stand open; the rest are counted by severity.
- **A table opens on ten rows with the sorted column drawn** (`UX-4491`), its tools on one line, and one press shows the rest.
- **A section's head is one quiet row** (`UX-4492`), on a phone too.

```text
131 elements built, px           before    after
landed, 1440                      3,748    2,434
landed, 390                       7,027    4,323
every chapter open, 1440         25,576   17,327
every chapter open, 390          39,147   26,701
```

One limit moved: the page's own half of an export, 182,000 to 187,000 bytes. The landed, compact and opened heights are held lower.

## Checks

- **20 of 20 mutations red**, in the tasks' Outcomes. One passed at first, and its bound is now asked on its own.
- The 458 test files that read the page ran before the pull request. They found four faults, all fixed: the rows a table holds back were not dimmed by a
  focus, the rail did not mark a one-line section a link landed on, two sections of one name read alike in the rail, and a
  claim that names no figure announced rows. The others were limits, places and selectors that the new page moves.
- Every sentence the round adds was read against what it counts:

```text
sentence                              counts                                                    on the 131-element build
as a table of N rows                  every row of the table under the line, not the ten shown  31, 5 and 3
as N figures                          the figures under the line                                8 and 4
More findings, N: by severity         the rows behind it, and those also noted                  21 of 26
Show N more rows                      the rows held back, after a filter                        -
This report makes N claims            the claims; 11 of 27 name no field, so the first form,    27
                                      "each with the figures it was read from", was wrong
```

- Desktop, phone, dark, light and paper were looked at on real builds of 131 and 43 elements and a generated one.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-4490 to UX-4492 | three rows filed and closed | 1298k | 413 | 125.5 m | $27.78 |
