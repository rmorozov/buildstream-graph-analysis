# Round 333 - say what the run already knows

Run on 2026-12-26 on `claude/project-thread-kuv30q`, base main `ff96efc7c`. Ruslan chose the second cleanup batch; this lane took the answers that leave out
what the run beside them holds.

```text
closed        UX-3622, 3741, 3771, 3776, 3778
filed         none; UX-3900 to UX-3919 unused
raised        UX-3470, Low to Medium: closing UX-3776 left three Lows of one group with no row above them, and it is the one that needs the other two
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What a user sees

- `bga compare --fail-on-regression` that passes names each element that only one run has and that it took from a cache. The exit code is as before: Ruslan chose
  "Pass, and say what it could not judge" over a gate that refuses.
- **`bga whatif` with nothing chosen exits 2, where it exited 0.** A script that calls it so stops there now.
- The history chart draws a build that failed or was stopped as a cross, not a square.
- A load, busy cores and lost core-seconds print without a times sign.

## Checks

- **Mutations**: each new guard reddened, the tables in the five task files.
- **Old against new**: 150 random pairs of runs, seven fields of the comparison equal on all.
- **The whole suite**, on a trial of main with 556, 559 and 560 joined: 30 of 29,142 failed. Six failed without this lane too; the others are repaired.
  Among them, 18 more quantities had been called a count, against `UX-341`; that went back.
- **Breaker and two verifiers**: no High. The disclosure list lacked a new key, a log cut at its head was quoted as the build's error, and elements that the candidate did not need were listed; all repaired, each with its guard.
- **Breaker again, on the finished code**: no High, one Medium and three Lows, all of this lane and all repaired with a guard: a build after `cd p;` told as finished, a passed gate
  that exits 1 where standard error is full, a wheel's mark beside an auth it kept, and a refused log read from a pipe that hung.
- **Codex and CI**: the repair for a full standard error still exited 120, since Python flushes again at its end. This container sets `PYTHONUNBUFFERED`, which hid it.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | - | UX-3771 | no High; a report block was undeclared for the bundle, and a cut log and a traceback were quoted as the build's error | 180k | 44 | 6.8 m | $2.04 |
| verifier | haiku-5-5 | - | UX-3622 | blind: five rows; weak guards named | 176k | 64 | 9.6 m | $0.49 |
| verifier | sonnet-5-6 | - | UX-3776 | two rows pass, held on elements the candidate did not need and on two lint reds | 175k | 54 | 14.8 m | $1.40 |
| breaker | opus-5-6 | - | UX-3771 | second pass: no High; one Medium and three Lows, all repaired | 155k | 30 | 9.4 m | $1.78 |
| session | opus-5-6 | - | UX-3776 | five rows closed | 915k | 202 | 199.1 m | $16.31 |
