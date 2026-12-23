# Round 251 - a killed or full-disk run keeps its report

Run on 2026-12-23, begun the evening before, on `claude/project-thread-x615im`, base main `7fcf16725`. Ruslan chose this lane from the
robustness batch, before a long patched build of a project of thousands of elements.

```text
closed        UX-2632 (a torn sandbox row), UX-1836 (a log reader that cannot start), UX-1827 (one failed copy ended the
              rest), UX-1682 (a bad number), UX-1611 (a cut block's half path), UX-1610 (a record run on from a cut one),
              UX-1796 (a flush cut at exit), UX-2650 (a refused sampler thread), UX-2510 (the default element-path),
              UX-2681 (`bst` given by its path), UX-2682 (a disk that fills during the build)
filed         UX-2680 (the hook marks a refused write's paths seen), open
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
- **Code**: three breaker passes, 3 new Highs, none in the last. Both Highs of the first and the one of the second were a figure or a verdict
  read from an input known to be short; the rule is now the Decision's last invariant.
- **Verifiers**: two, blind to each other; the wider one found 15 existing tests red and two cuts in a row read as whole.
- **Mutations**: 162, each red. The first list of 78 ran beside a guard that was red without them, in a process of its
  own; every one was run again over a green baseline.
- **Speed**: 67 MB of paths, the record pass 0.69 s against 0.50 to 0.63 s on main, the opens pass 0.94 against 0.89.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-2632 | design pass: 18 findings, all answered before the build | 146k | 26 | 4.6 m | $1.54 |
| verifier | haiku-5-5 | high | UX-2632 | blind: six rows hold, three in part | 211k | 94 | 12.7 m | $0.79 |
| verifier | opus-5-6 | high | UX-2632 | 15 existing tests red, two Highs; every one answered | 553k | 64 | 36.1 m | $4.48 |
| breaker | opus-5-6 | high | UX-2632 | three code passes: 3 new Highs, all answered; the last pass found none | 784k | 68 | 63.9 m | $6.76 |
| session | opus-5-6 | unknown | UX-2632 | nine rows shaped, built, falsified and closed; one filed | 920k | 239 | 96.8 m | $19.27 |

## Breaker Lows

- low · `tools/bst_native_build_tracer.py` · identity · a hard link to the report keeps the old bytes · `ln p.json q.json; bga capture run . p.json`
- low · `tools/bst_native_build_tracer.py` · failed-write · a START cut just after a space in `cmd=` takes the next record as its argv; the read sets are withheld, that process is unsaid · `START .. cmd=cc START .. cmd=true`
- low · `tools/jobserver/controller.py` · capacity · a pool thread refused its start ends the capture with a traceback before the build; the broker's and the admission queue's too · `RuntimeError at Thread.start under --jobserver`
