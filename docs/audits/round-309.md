# Round 309 - the review gate finds small slowdowns again

Run on 2026-12-25 on `claude/project-thread-mtvilz`, base main `698d477bb`. Ruslan picked this lane from the backlog overview: win back what
`UX-3424` gave up, without failing unchanged builds on a slower host again.

```text
closed        UX-3425 (a regression in a few elements drowns in the build's total)
              UX-3560 (`--allow-cross-host` opens the gates on two hosts, and then none of them runs)
              UX-3601 (a change beside the critical path settles a total that it did not lengthen)
              UX-3600 (the CI comment says "changed cache key" of elements whose key did not change)
filed, open   none; UX-3602..UX-3619 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What a reader sees

The elements with a new cache key are judged by themselves against the unchanged ones, and a line under the verdict says the result:

```text
the 10 timed elements with a new cache key took 25% longer than the unchanged ones predict (18% to 32% longer with noise), 37.1s in all
```

Where the unchanged elements' scatter leaves the total's direction open, that line decides the verdict and the gate. Simulated pairs that fail at the
default 1%, equal hosts (`docs/audits/data/round-309/rekeyed_power.py`, 300 pairs a cell):

```text
unchanged + re-keyed    change           total alone   round 306   now
30 + 5, ~15 s           none             25%           0           0
                        +25% on five     75%           32%         71%
60 + 5, ~3 s            none             32%           0           0
                        +25% on five     66%           2%          43%
290 + 10, ~15 s         none             0             0           0
                        +25% on ten      36%           11%         28%, and named in 100%
```

- The changed elements decide only where they made at least half of the build's movement, by the recorded schedule (`UX-3601`).
- The gate still asks that the build took longer: ten slower elements of 300 are named, and fail it only when the total is over the limit.
- **A pipeline that passes `--allow-cross-host` or `--blend`** had no gate at all: every pair passed with a warning. Its gates now run and can exit 4 or 5.
  Two hosts are read against their unchanged elements, so a slower runner alone does not fail a build that kept five or more.
- The CI comment's row says what the exit code does: `refused`, `not applied`, or a verdict.

## Budget raised, for the owner's veto

- The selector's p90 84 to 86 and max 295 to 297, two new guards that compare two runs (`tests/unit/test_the_loop_stays_fast.py`).

## Checks

- **Noise rules compared**: three over 80 cells with nothing changed; the one taken names at most 6% and fails at most 5%.
- **Verifier**: held the rows with ten findings. Whole-second rounding named up to 14% of short elements that did not change; a failed build was told that its
  elements got faster; a small change was blamed for others' noise. Nine fixed, one filed as `UX-3601`.
- **Codex** found that one again on PR 540, so it is fixed here: the changed elements settle a total only by what they did to the build. The first fix
  replayed the build, and Codex and a table of 432 pairs found it wrong three times: an unchanged fetch scaled with its build, a queue taken in another
  order, a recorded delay lost. The recorded schedule is now timed again instead, and the table agrees in every verdict and every second.
  Its price in the first table's rows is 78 to 71, 51 to 43 and 29 to 28.
- **Mutations**: 59, all red but one: a condition that another already held, removed.
- **Not measured**: real captures; the pairs are simulated.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| verifier | sonnet-5-6 | high | UX-3425, UX-3560 | HOLD, 10 findings: 9 fixed, 1 filed | 167k | 53 | 39.6 m | $1.41 |
| session | opus-5-6 | unknown | UX-3425, UX-3560, UX-3600 | measured, designed, built, closed | 377k | 67 | 35.4 m | $6.48 |
