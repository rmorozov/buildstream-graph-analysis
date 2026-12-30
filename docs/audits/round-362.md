# Round 362 - the two-plane page past its first screen

Run on 2026-12-30 on `claude/project-thread-ovhpst`, on top of round 361. The owner asked what to redraw next, saw the proposal on a real
build, and chose all of it.

```text
closed        UX-4486, UX-4487, UX-4488 (filed here, Medium); UX-4489 (filed here, Low)
filed         UX-4493 (Low): the analysis's own sentences say a ceiling as a saving
unused        UX-4490 to UX-4492, UX-4494 to UX-4499
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was found

Past the first screen the page of a build of 131 elements was 61,108 px tall. The 24 element cards were a third of it, and 22 of 56 sections
answered their own question with a list of figures. The table of overcommitted windows listed 40 samples of 2,812, all from the first
twelve minutes of a build that was overcommitted for 92% of 1 h 42 min.

## What changed

- **An element card is a row that opens** (`UX-4486`).
- **Samples that touch are one stretch, and the machine chapter draws them** (`UX-4487`) under the busy cores, on the build's own time axis.
- **A section says its answer first** (`UX-4488`); more than four figures fold under it.
- **The rail lists a table cell's fold only by its row's name** (`UX-4489`).

```text
every chapter open, px              before    after
131 elements built, 1440            61,108   25,641
131 elements built, 390            125,935   45,827
43 elements built, 1440             56,344   25,676
389 elements built, 1440                 -   24,220
```

One limit moved: the page's own half of an export, 178,000 to 182,000 bytes.

## Checks

- **33 of 33 mutations red**, in the tasks' Outcomes.
- The page was looked at on real builds of 43, 131 and 389 elements, on a phone, in dark and in light. The 389-element capture carries an
  analysis from before this round. Its rows are samples, and the page called one the longest stretch; it no longer does.
- The 356 test files that read the page ran before the pull request, and 158 tests failed. One fault stood behind most of them. They also
  found three tables gone from the page, a door that opened nothing, a focus that left its row open, and Jump without the graph's levels.
  All are fixed. The others were limits, counts and selectors that the new page moves; each is noted where it is set.
- The list of files that read the page was 91 short, and CI's first run failed 20 tests in ten of them. Two faults were the page's own:
  Back or a link opened every row at once, and tables inside a row had no name. The rest were limits and places the rows moved.
- CI read the foot of one page a pixel from its end: its height is a fraction and `scrollHeight` is not. A pixel now counts as the end.
- CI's second run failed three tests that pass on the machine the round was built on. CI draws in DejaVu Sans and that machine in Inter; run
  with CI's font, all three failed there too. One was the page's fault: a link pressed while another still settled was landed on, and then the
  page went back to the first. A later landing now ends an earlier one. The other two were readings taken through that fault.
- The outside review of `33af73810` left three findings, all fixed: a projected saving said as a promise, a longest stretch read off a cut
  table, and four closed tasks without their acceptance run. The other answers were read again for the first two faults, and two more were reworded.
- The review of `98d6eff2f` left one: a row said "saves 5.9 min" of a replay with the element at no time. Every place that says a saving was read:

```text
where                                  said                                     now
an element's row                       saves X                                  saves up to X, its basis on the figure
What to fix first, each action         saves X                                  the same
Jump, an element's hint                saves X                                  saves up to X
What if I fix these, the total         5 fixes → 34% faster                     up to 34% faster
Choose the fixes, the answer           The build drops to X, saving Y           If these took no time, the build would drop to X, saving Y
The chain, drawn, a box's hint         fixing it shortens the path by X         by up to X
What is fixing these together worth?   a projection, and says so                unchanged
How much faster could this graph go?   a projection, and says so                unchanged
How much faster could this run be?     no schedule finishes more than X sooner  unchanged: a proven bound
Worth asking, an edge                  the replayed build is X shorter          unchanged: a replay, and says so
A next step, "would save"              conditional                              unchanged
Findings, Why #1, an element's advice  fixing it saves X; is worth X            on main before; the terminal's words too: UX-4493
```

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-4486 to UX-4489 | four rows filed and closed | 686k | 287 | 115.7 m | $17.38 |
