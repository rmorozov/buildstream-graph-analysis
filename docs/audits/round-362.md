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

- **46 of 46 mutations red**, in the tasks' Outcomes.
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
What if I fix these, the total         5 fixes → 34% faster                     up to X off the critical path, 34% of the run's Y
Choose the fixes, the answer           The build drops to X, saving Y           If these took no time, the critical path would drop to X, saving Y
The chain, drawn, a box's hint         fixing it shortens the path by X         by up to X
What is fixing these together worth?   a projection, and says so                unchanged
How much faster could this graph go?   a projection, and says so                unchanged
How much faster could this run be?     no schedule finishes more than X sooner  unchanged: a proven bound
Worth asking, an edge                  the replayed build is X shorter          unchanged: a replay, and says so
A next step, "would save"              conditional                              unchanged
Findings, Why #1, an element's advice  fixing it saves X; is worth X            on main before; the terminal's words too: UX-4493
```

- The review of `7112c5b65` left three, again answers that said something other than their field. Each answer this round added was then read
  against the field's definition in `bga/schemas.py` and the code that computes it, and for a figure that is missing, cut or tied. None was dropped:

```text
section                   what the field is                                                   what the answer said wrong, and says now
idle cores, overcommitted share of the sampled time; load over the cores counts, or swap      "of the build", "more work than cores"; both now as the field has it
  the longest stretch     off a table cut at 40; an analysis from before lists samples        told apart by a key that analysis has too; now by the count of stretches,
                                                                                              published with this round, which also says when the table is cut; a tie is said
occupancy                 tasks at once, mean and peak over the run                           right
utilisation               shares of core capacity, a running task counted as one core         "the builders' time"; now the capacity, and how a task counts
floors                    the measured run less a bound that keeps each task's duration       "the same work"; now "every task as long as it was"
ready queue               time with ready work whose own slot was free; the peak is tasks     "free builder", "elements"; now "free slot", "tasks". No answer without slots
graph metrics             depth counts dependencies on the longest chain                      "up to N deep"; now "N on the longest chain"
bottleneck                every other element is upstream or downstream; unbranched chains    "holds up", "run in series"; now both as the field has them; a tie is said
parallelism               elements in a level of the graph                                    right
sensitivity               every element without slack at no time, on every path as long       "every element on the critical path"; now also on any path as long
joint saving              the critical path with these at no time; each alone, added up       right; one element alone no longer has a sum
cache                     restored over built plus restored                                   a share of what was not said; now "of the two together"
envelope, resource blast  the analysis's own headline                                         not the page's words
the basis of "saves up to" the critical path with the element at no time                      "the replay"; now the critical path
```

- The review of `38ecf2e4a` left two, in the analysis: the ranking by length could push a stretch that swapped off the table, and
  `swap-observed` read the table; and a stretch asked as a whole lost a task that was ready through part of it. The finding now reads every sample
  that swapped, and a stretch asks each of its samples. Everything that reads the two tables, against `main` at `fb5996d8a`:

```text
reader                                what it takes                       against main
swap-observed: finding, terminal,     the samples that swapped, now all   the same, but where main's own cut at 40 lost them: one real capture
  page, provenance, readers           of them                             wrote 16 pages to swap and main said nothing
the tables in analyze's JSON          the rows                            intended: a stretch a row, ranked by length
document_shape                        the document's own leaf counts      follows the rows
the page: tables, lanes, sentences    the rows and the counts             intended
bounds for Perfetto, a row's          start_us, end_us                    intended: the stretch's own
compare, gate, correlate, whatif      nothing: they read neither table    the same
the terminal report                   only the finding                    the same but for the capture above

analyze, text and JSON, on every run under tests/fixtures (18) and 12 real captures: 30 analysed, 13 with a host series;
no other key differs but the two new counts
```

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-4486 to UX-4489 | four rows filed and closed | 686k | 287 | 115.7 m | $17.38 |
