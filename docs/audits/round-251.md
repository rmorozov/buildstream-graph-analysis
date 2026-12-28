# Round 251 - a killed or full-disk run keeps its report

Run on 2026-12-23, begun the evening before, on `claude/project-thread-x615im`, base main `7fcf16725`. Ruslan chose this lane from the
robustness batch, before a long patched build of a project of thousands of elements.

```text
closed        UX-2632 (a torn sandbox row), UX-1836 (a log reader that cannot start), UX-1827 (one failed copy ended the
              rest), UX-1682 (a bad number), UX-1611 (a cut block's half path), UX-1610 (a record run on from a cut one),
              UX-1796 (a flush cut at exit), UX-2650 (a refused sampler thread), UX-2510 (the default element-path),
              UX-2681 (`bst` given by its path), UX-2682 (a disk that fills during the build)
filed         UX-2680 (the hook marks a refused write's paths seen), UX-2683 (a killed shim leaves its build running), UX-2684 (a refused
              samples file is never named), UX-2685 (a cut row's fuse CPU, unexplained), open
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

On an 8 MiB tmpfs with 90 KB left `bga snapshot` ended in a traceback on main; here it writes the whole report, names the
record it lost and exits 1. `exitrace`, 900 runs: every cut block was told and no partial path kept.

BuildStream 2.8.2, 300 elements, 4 CPUs, this branch against main:

```text
a whole build                    25,856 processes on both, the same per element and per binary
the same trace on both           the same report, JSON and text; the same `bga analyze`
SIGTERM, Ctrl-C, kill -9 of bst  a report each, exit 143, 130, 247
kill -9 of bga                   no report; the trace left behind reads, 6,784 processes
a disk full mid build            four ways: a report each. Main: none in three, bst's own failure in the fourth
```

Those builds found `UX-2681`, on main too, and `UX-2682`, which no stubbed test had.

## The gates

- **Design**: one breaker pass, 18 findings, answered in the Decision before the build.
- **Code**: six breaker passes, 6 new Highs, none in the third, the fifth or the sixth. The first three were a figure or a verdict
  read from an input known to be short, the three of the fourth a stopped build read as a finished one.
- **Codex**: one finding on `d6768fc18`, a refused second write of the report behind exit 0; fixed in `UX-1827`, clean on
  `f4023c25b`. A seventh pass on that fix and an eighth on the head joined with `UX-2440`: no new High.
- **Verifiers**: two, blind to each other; the wider one found 15 existing tests red and two cuts in a row read as whole.
- **Mutations**: 179, each red. The first list of 78 ran beside a guard that was red without them, in a process of its
  own; every one was run again over a green baseline.
- **Speed**: 67 MB of paths, the record pass 0.69 s against 0.50 to 0.63 s on main, the opens pass 0.94 against 0.89.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-2632 | design pass: 18 findings, all answered before the build | 146k | 26 | 4.6 m | $1.54 |
| verifier | haiku-5-5 | high | UX-2632 | blind: six rows hold, three in part | 211k | 94 | 12.7 m | $0.79 |
| verifier | opus-5-6 | high | UX-2632 | 15 existing tests red, two Highs; every one answered | 553k | 64 | 36.1 m | $4.48 |
| breaker | opus-5-6 | high | UX-2632 | three code passes: 3 new Highs, all answered; the last pass found none | 784k | 68 | 63.9 m | $6.76 |
| breaker | opus-5-6 | high | UX-2682 | after the real builds, three passes: 3 new Highs in the first, none after; all answered | 428k | 95 | 23.7 m | $5.05 |
| breaker | opus-5-6 | high | UX-1827 | the Codex fix, then the head joined with main: no new High; two rows filed | 201k | 33 | 9.9 m | $1.85 |
| session | opus-5-6 | unknown | UX-2632 | eleven rows shaped, built, falsified and closed; two filed | 1586k | 477 | 225.8 m | $36.69 |

## Breaker Lows

- low · `tools/bst_native_build_tracer.py` · identity · mixed-files · a hard link to the report keeps the old bytes · `ln p.json q.json; bga capture run . p.json`
- low · `tools/bst_native_build_tracer.py` · failed-write · lost-data · a START cut just after a space in `cmd=` takes the next record as its argv; the read sets are withheld, that process is unsaid · `START .. cmd=cc START .. cmd=true`
- low · `tools/jobserver/controller.py` · capacity · stops · a pool thread refused its start ends the capture with a traceback before the build; the broker's and the admission queue's too · `RuntimeError at Thread.start under --jobserver`
- low · `tools/bst_log_to_chrome_trace.py` · identity · message · a later command with the word `build` in it and no return line marks a hand-kept log of a finished build unfinished · `bst artifact checkout a.bst --directory build`
- low · `tools/sandbox_daemons.py` · failed-write · wrong-figure · a cut sandbox row leaves its fuse CPU unattributed with no reason given; the report counts the cut row elsewhere · `load_and_summarize, the first of two invocation rows cut`
