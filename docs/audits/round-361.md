# Round 361 - the two-plane page, drawn again

Run on 2026-12-30 on `claude/project-thread-ovhpst`, base main `c4c7609e2`. The owner asked whether the page has room for a new look, saw the
proposal on two real builds, and chose all of it.

```text
closed        UX-4481, UX-4482, UX-4483, UX-4484 (filed here, Medium); UX-4480, UX-4485 (filed here, Low)
unused        UX-4486 to UX-4499
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was found

On a build of 1 h 42 min, with 131 elements built, the first screen never said how long the build took, nor that its cores had been
overcommitted for 92% of it. A third of the screen was empty, and 17 open cards were 5,133 of the page's 8,083 px.

## What changed

- **The first screen is the build** (`UX-4483`): its length, what limited it, and a picture of it over its own time (`UX-4482`), from a series
  that `analyze/v7` now publishes (`UX-4481`). The fixes stand under it, each saving drawn inside what its element took.
- **A finding is a row that opens** (`UX-4484`), and **the rail is a map with its tools under it** (`UX-4485`).
- **A curve that fills its column has round dots** (`UX-4480`).

```text
landed page at 1440, px        before    after
131 elements built              8,083    3,748
43 elements built               7,579    3,595
4,002 elements, generated           -    2,861
```

Three limits moved, all chosen by the owner: a fifth type size for one line, a fifth drawing instrument, and 8,000 bytes of page.

## Checks

- **17 of 17 mutations red**, in the tasks' Outcomes.
- The page was read by keyboard and through the browser's accessibility tree on three builds. That found the picture's lanes read out as images
  with no name, which is fixed and guarded.
- The 347 test files that read the page ran before the pull request. They found one fault, a table opened to the full width under a first
  screen that stayed, and it is fixed. The others were limits, orders and wordings that the new page moves; each is noted where it is set.
- Phone, paper, dark and light were looked at on both real builds.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-4480 to UX-4485 | six rows filed and closed | 938k | 231 | 67.3 m | $16.68 |
