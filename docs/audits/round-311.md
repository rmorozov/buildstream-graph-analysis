# Round 311 - what can collect the early cutoff

Run on 2026-12-25 on `claude/project-thread-8gh4qu`, base main `358db8101`. A design, no product code: Ruslan picked the lane from the backlog overview.

```text
closed        none; the design is docs/design/early-cutoff.md
filed, open   UX-3620, the lookup in front of the sandbox; UX-3621, a capture names what was answered; UX-3622..UX-3639 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What it says

A non-strict lane saves the most and gives wrong outputs: on round 303's five updates it would have left 1 to 26 of them different from the merge lane's. A lookup in front
of the sandbox, in an unpatched BuildStream, saved what `bga cutoff` predicts, and the outputs that moved were round 303's:

```text
         full build   the update   answered   predicted   outputs that differ
meson        1162 s        342 s         42          42   round 303's three
expat        1612 s       1168 s         33          33   round 303's two
```

Round 303 wrote that BuildStream has no cutoff. It has one under remote execution, at the sandbox command, and not in the local sandbox.

## The inputs, to run it again

- **The toy project**: `bash docs/audits/data/round-311-cutoff/mechanisms.sh WORK VENV`, about 40 s; [its output](data/round-311-cutoff/mechanisms.txt).
- **freedesktop-sdk**: a dispatch of `real-project-capture.yml` as in [round 303](round-303.md#the-inputs-to-run-it-again), list A, with the word `cutoff` after the file
  in `target` and the builds `before`, `repeat` and `after`. [meson](https://github.com/rmorozov/buildstream-graph-analysis/actions/runs/51720434481),
  [expat](https://github.com/rmorozov/buildstream-graph-analysis/actions/runs/51720436942).
- **What each command was answered** is `answers.json`, one per build, in the runs' `PAIR:` log lines.
- **The non-strict column** is counted from `bga cutoff --format json` on round 303's runs: `cause` is `dependency`, and wrong when `verdict` is `different` too.

## Checks

- **By hand in this container, on the toy project**: an evicted output, a second machine on one shared action cache, a bga capture with and without `--jobserver 4`,
  another `--max-jobs`, and a non-strict build that took another branch's output. The page's section 4 says which cases were not read.
- **Codex, on `761cbc7e7`**: one finding, that the design said every output matched a full build's while each was compared with *before*. Right; the claim is
  narrowed, and `UX-3620`'s acceptance test makes the comparison.
- **Not measured**: whether the update's outputs equal a full build's byte for byte, the update without the cutoff on the same runner (the wall times compare it with the full build before it), python3, images, a slow or dead server.

## What stays

`cutoff_pair.py --cutoff` and `early_cutoff_run.py`, prototypes for the next reading; the workflow's scheduled captures run as before.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | unknown | early cutoff design | five routes tried; 75 of 75 predicted elements answered on two real updates | 309k | 79 | 75.5 m | $5.99 |
