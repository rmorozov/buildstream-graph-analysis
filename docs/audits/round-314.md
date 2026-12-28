# Round 314 - guides that say what the tool does

Run on 2026-12-25 on `claude/project-thread-xbp3yx`, base main `698d477bb`. The guides' part of the release list.

```text
closed        UX-2655 (the pool and memory), UX-1753 (three finding ids), UX-1755 (starved time),
              UX-1790 (which -jN the make wrapper finds), UX-1495 (what the jobserver package imports)
filed         none; UX-3680..UX-3699 unused
then          UX-1754 (the compare verdict across hosts), in a second pull request, after the review-gate change (round 309)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What a reader sees

- `jobserver.md` has a section, *When memory is short*: when the pool stops widening, narrows and widens again, what the patch and `--plan` change,
  and the four causes in a report that say memory was the reason.
- `cli.md`'s finding table has `junction-cache-gap`, `upstream-exposure` and `pruning-edge`. Its guard had come to read no id at all.
- `json-contracts.md` defines `starved` as it is measured since `UX-1571`.

Three of the rows had aged: two notices that `UX-1790` wanted explained are gone, and three of `UX-1495`'s four sentences were already right.

- `cli.md` says when `bga compare`'s verdict has the other sign than the total, with an example it was checked against, and that on two hosts
  `--fail-on-regression` takes the median element's ratio out only with `--discount-shift` (`UX-1754`). Until then an equal total could read
  `REGRESSED` and pass its gate with no page saying why.

## Architecture review 68

The merge steward asked for it here: the open pull requests together pass the bound of 25 closed rows. It read 22 rows, fixed ten statements and filed none.
Most came from one change: `--fail-on-regression` now takes out what the machine did (`UX-3424`), and three pages still used its false alarms as an argument.

## Checks

- **Verifier**: held three rows, and was right on each. The first text on memory was true without `--plan` only, and one table row had an edge backwards.
  The memory and starved-time guards now run the code beside the sentences.
- **Mutations**: 24, all red but one at first (a string found in a second sentence), which the guard now tells apart.
- **Not measured**: no real build was run; the behaviour described is that of the tree, read and scripted.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| verifier | sonnet-5-6 | high | UX-2655, UX-1753, UX-1755, UX-1790, UX-1495 | PASS on two, HOLD on three; four sentences were false in one mode or another | 463k | 62 | 27.1 m | $2.24 |
| session | opus-5-6 | unknown | UX-2655, UX-1753, UX-1755, UX-1790, UX-1495 | wrote, corrected, measured, closed | 329k | 64 | 27.9 m | $5.41 |
| session | opus-5-6 | unknown | UX-1754 | architecture review 68: ten statements fixed, no row filed | 154k | 31 | 2.7 m | $2.16 |
| session | opus-5-6 | unknown | UX-1754 | written after round 309's gate change, closed | 339k | 12 | 2.9 m | $3.38 |
