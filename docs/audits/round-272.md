# Round 272 - a capture reports its own build (lane B)

Run on 2026-12-23 on `claude/project-thread-fi5trn`, base main `fa46ef014`, main merged in. Ruslan picked lane B from the fourth
robustness batch.

```text
closed        UX-2803 (an old invocation log read as this build's), UX-2800 (a Ctrl-C before the build told as a partial build),
              UX-2802 (a refused capture empties the earlier log)
filed         UX-3020 (an old run directory stays beside this build's report, Medium, on main too), UX-3021 (Low)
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

For a user this changes: a Ctrl-C before the build leaves the earlier files and no snapshot directory; a script whose log was refused
before `bst` exits 1, not 2; a script over a `--wrapped-log` that is a FIFO, a device or a directory is refused with exit 2.

## The gates

- **Design**: one breaker pass, 14 attacks, answered in the Decision before the build.
- **Verifiers**: two, blind to each other; one held on a lost partial build and on words that are not true under a script. Answered.
- **Code**: passes one to five found ten new Highs, eight of them builds that lost their records. Six of the ten came of one guess, the
  capture reading a log to tell who wrote it, and each answer refined the guess. It went for a fact: the shim, which alone knows that it
  started no `bst`, takes its own log back. SIXTH
- **Mutations**: MUTS

## Agents

AGENTS

## Breaker Lows

- low · `tools/bst_run_wrapped.py` · signal · a shim killed between the start of `bst` and its mark, its log removed by the script, is no build · `kill -KILL there`
- low · `tools/bst_native_build_tracer.py` · unrun-mode · an all-cached `bst` a script runs by its path after a refused shim log leaves no report · `bst build x || ../bin/bst build x`
- low · `tools/bst_native_build_tracer.py` · failed-write · a shim that will not run is found after the earlier invocation and argv logs went · `ShimWillNotRun, --invocation-log`
- low · `tools/bst_native_build_tracer.py` · unrun-mode · a capture without `--jobserver` keeps an earlier one's jobserver files (main too) · `--jobserver 4, then none`
- low · `tools/bga_snapshot.py` · signal · a Ctrl-C before the capture proper leaves a snapshot directory (main too) · `SIGINT at _producer_stamp`
