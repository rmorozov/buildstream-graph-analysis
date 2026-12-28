# Round 272 - a capture reports its own build (lane B)

Run on 2026-12-23 on `claude/project-thread-fi5trn`, base main `fa46ef014`, main merged in. Ruslan picked lane B from the fourth
robustness batch.

```text
closed        UX-2803 (an old invocation log read as this build's), UX-2800 (a Ctrl-C before the build told as a partial build),
              UX-2802 (a refused capture empties the earlier log)
filed         UX-3020 (an old run directory stays beside this build's report, Medium, on main too), UX-3021 (Low),
              UX-3022 (a FIFO or a device at `--wrapped-log` is replaced under a script, Medium, on main too)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

Whole captures over a fake `bst` (`tests/capture_cells.py`), every named output seeded with an earlier build's rows:

```text
                                                  main                                  here
a build that runs no sandbox                      the earlier rows in the report        none of them
Ctrl-C while a sleep lock is waited for           "a partial build", a report of 0      "before the build started", no report
the pool cannot open                              the earlier log and samples emptied   every earlier file as it was
a snapshot whose log is refused before `bst`      its directory kept                    no directory
```

For a user this changes: a Ctrl-C before the build leaves the earlier report and rows and no snapshot directory, and writes no report of
0 processes; a script whose log was refused before `bst` started exits with "bga saw no build start".

## The gates

- **Design**: one breaker pass, 14 attacks, answered in the Decision before the build.
- **Verifiers**: two, blind to each other; one held on a lost partial build and on words that are not true under a script. Answered.
- **Code**: passes one to six found eleven new Highs, most of them builds that lost their records in the answer to the pass before.
  Eight came of one guess, the capture reading a log to tell who wrote it. It went for a fact: the shim, which alone knows that it
  started no `bst`, names its log as it leaves it, and any other log is a build's. The seventh pass, limited to that, found
  one more (a second build by its name after a shim gave up); its answer only widens what is a build, and was read back on that pass's own cases.
- **Advisor**: asked for by the owner after the fifth pass. No redesign, two fixes, a cut (`UX-3022`) and a stopping rule, in `UX-2803`.
- **Mutations**: 44 on the way, two of them green: one condition was redundant and went, one is a second look that stays. Then 10 on the last
  form of the rule, all red, one of them after a cell was added.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-2803 | design pass: one new High, 14 attacks, answered before the build | 120k | 20 | 381.8 m | $1.08 |
| breaker | opus-5-6 | high | UX-2803 | first code pass: two new Highs, answered | 157k | 23 | 407.1 m | $1.55 |
| verifier | haiku-5-5 | high | UX-2803 | blind: the rows hold, sizes red | 135k | 22 | 423.9 m | $0.04 |
| verifier | opus-5-6 | high | UX-2803 | hold: a lost partial build, words not true under a script; answered | 340k | 25 | 430.4 m | $2.27 |
| breaker | opus-5-6 | high | UX-2803 | second code pass: two new Highs, three Mediums, answered | 180k | 25 | 13.9 m | $2.00 |
| breaker | opus-5-6 | high | UX-2803 | third code pass: one new High, two Mediums, answered | 127k | 25 | 8 m | $1.32 |
| breaker | opus-5-6 | high | UX-2803 | fourth code pass: two new Highs, three Mediums, answered | 99k | 17 | 5.7 m | $1.07 |
| breaker | opus-5-6 | high | UX-2803 | fifth code pass: three new Highs, one Medium; the guess they share was taken out | 96k | 11 | 5.2 m | $0.90 |
| breaker | opus-5-6 | high | UX-2803 | sixth code pass: one new High, one Medium, answered | 110k | 16 | 6 m | $1.02 |
| advisor | fable-5-2 | unknown | UX-2803 | no redesign: two fixes, a cut and a stopping rule | 104k | 13 | 2.7 m | $1.68 |
| breaker | opus-5-6 | high | UX-2803 | seventh code pass, one diff: one new High, answered and read back | 81k | 14 | 11.9 m | $0.71 |
| session | opus-5-6 | unknown | UX-2803 | three rows built, falsified and closed; three filed | 642k | 152 | 150.3 m | $12.52 |

## Breaker Lows

- low · `tools/bst_run_wrapped.py` · signal · message · a shim killed between the start of `bst` and its mark, its log removed by the script, is no build · `kill -KILL there`
- low · `tools/bst_native_build_tracer.py` · failed-write · mixed-files · a shim that will not run is found after the earlier invocation and argv logs went · `ShimWillNotRun, --invocation-log`
- low · `tools/bst_native_build_tracer.py` · unrun-mode · mixed-files · a capture without `--jobserver` keeps an earlier one's jobserver files (main too) · `--jobserver 4, then none`
- low · `tools/bga_snapshot.py` · signal · mixed-files · a Ctrl-C before the capture proper leaves a snapshot directory (main too) · `SIGINT at _producer_stamp`
