# Round 241 - one owner for a capture's signals and streams: Ctrl-C or a hangup leaves nothing running

Run on 2026-12-22 on `claude/project-thread-50ebaw`, base main `400aa292e`, caught up to `64df99f03`. Ruslan chose the
interrupt lane from the robustness batch. One systems lane: designed before built (UX-1904), a keeper track and an owner
track, a verifier pair on each, and four breaker passes, three of them on the code with real BuildStream 2.8.2.

```text
closed        UX-1931 (the owner), UX-1825, UX-2431, UX-2432 (built in it), UX-2232, UX-2233, UX-2234 (the keeper)
filed         UX-2530 (under gnome-session-inhibit an interrupt ends the inhibitor and bst builds on)
              UX-2531 (a wrapped capture inside a wrapped capture never builds)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

| cell | base | now |
|---|---|---|
| the terminal closes | exit -1, bst and casd left, no status file | 129, none left, both status files whole |
| Ctrl-C with a dead `tee` | 120, bst and casd left | 130, none left |
| bst on the terminal, which closes (2.8.2) | over 45 s, 15 sandboxes stopped | 0.1 s, none left |
| 500 seeded storm captures (3.13, 3.11) | - | 0 wrong |

UX-1931's Outcome carries the commands and the 114 mutations.

## What a user sees change

- `--json > /dev/full` exits 1 where it exited 0, and stderr says why; an interrupt's own status is never replaced.
- A second Ctrl-C a second or more after the first ends the wait it lands in; the third step is SIGKILL for the tree.
- A service that the user's own `--wrapper` put in a session of its own is named on stderr and left running.
- `--bst-patch jobserver` refuses an interpreter on which the keeper's death signal does not survive the exec.

## The gates

- **Design**: 16 attacks (2 new Highs), each ruled on in UX-1931 before the build.
- **Keeper track**: both verifiers held, six findings, fixed in `5c7a9c9bd`.
- **Owner track**: both verifiers and the breaker held (0 new Highs, 3 Mediums), 13 items fixed in `47e2f2158`. The
  breaker's pass on that fix: 0 new Highs, one High the base has too and three Mediums, fixed in `393c85ce7`. Its
  pass on that one: 0 Highs, two Mediums fixed by the session with a guard each, and UX-2531, which the base has too.
  The steward's breaker on those and on the merge: 0 Highs, one Medium and one Low, fixed the same way.
- **Codex on 458**: one P2, a blocking write to `--wrapped-log` on a terminal, reproduced on a pty (5 of 5 cells red) and fixed.
- **Deviation**: both implementers ran at the definition's `high`, not the `medium` that `UX-1906` names for opus in signal code.

## Breaker Lows

- low · `tools/capture_owner.py` · ordering · interrupt · `first` is the lower signal number when two arrive inside one long C call · `TERM, then INT 0.3 s later: exit 130`
- low · `tools/capture_owner.py` · capacity · stops · the 8 spare descriptors refuse a snapshot at 16 open files, 20 is enough · `nf.py wt 16 -`
- low · `tools/bst_run_wrapped.py` · signal · interrupt · started with SIGINT ignored, a TERM or HUP 0.2 s after bst starts is dropped by bst and the build completes · `ignint.py wt plain 0.2 TERM`
- low · `tools/bst_run_wrapped.py` · capacity · lost-data · the log's 60 s wait is a total, so a slow FIFO reader is cut at 467,271 of 702,522 bytes · `s4slow.py wt fifo2000`
- low · `tools/stdio_sink.py` · capacity · hangs · a wrapper whose stderr stalls exits after 125.7 s, the shim and bga waiting 62 s each; bst ends at 4.8 s · `s4.py wt wrapstall`
- low · `tools/process_tree.py` · signal · mixed-files · the SIGKILL step leaves one dead FUSE mount in bst's cache, and the next build passes · `STOPBST=wedged after.py wt plain 3 all.bst`
- low · `tools/jobserver/controller.py` · signal · wrong-figure · an interrupted `--jobserver` run without the patch can write `balanced: false`, not null; the base does too · `make.py TREE 7`
- low · `tools/jobserver/keeper.py` · signal · hangs · a keeper launched with SIGCHLD ignored never returns; the base does too · `trap '' CHLD`
- low · `tools/bst_run_wrapped.py` · ordering · interrupt · bst 2.8.2 itself hangs on a SIGINT within 0.1 s of setting its handler, so the stop waits out its grace; bst alone does too, 4 of 4 · `plain.py, delay 0`
- low · `tools/bst_run_wrapped.py` · failed-write · stops · a scratch with no free inode ends a wrapper's second `bst build` in an ENOSPC traceback; the base does too · `rt.py wt inodes none`
- low · `tools/bst_native_build_tracer.py` · signal · lost-data · a Ctrl-C inside `start_build` comes before `owner.building`, so a paused reader's report is cut, with a log or without · `win.py popen nolog keeper`

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| architect | opus-5-6 | high | UX-1931, UX-2232 | two Decisions; prototyped, 1,100 storm captures with nothing left | 1044k | 66 | 65.3 m | $9.90 |
| breaker | opus-5-6 | high | UX-1931 | design pass: 16 attacks, 2 new Highs, each ruled on | 190k | 47 | 92.7 m | $3.33 |
| implementer | opus-5-6 | high | UX-2232, UX-2233, UX-2234 | keeper track and its six review fixes, 5c7a9c9bd | 555k | 48 | 174.8 m | $4.82 |
| verifier | opus-5-6 | high | UX-2232, UX-2233, UX-2234 | HOLD: D written after a blocking say; the check's own INT (fixed) | 190k | 28 | 162.9 m | $1.77 |
| verifier | haiku-5-5 | high | UX-2232, UX-2233, UX-2234 | blind HOLD: guard strength, the forking wrapper's reason (fixed) | 319k | 55 | 161.5 m | $0.49 |
| implementer | opus-5-6 | high | UX-1931, UX-1825, UX-2431, UX-2432 | owner track, 13 review items 47e2f2158, 4 breaker findings 393c85ce7 | 2728k | 268 | 430.6 m | $30.13 |
| verifier | opus-5-6 | high | UX-1931, UX-1825, UX-2431, UX-2432 | HOLD: about 12 green mutants, the snapshot's fallback gzip (fixed) | 768k | 47 | 279.7 m | $5.60 |
| verifier | haiku-5-5 | high | UX-1931, UX-1825, UX-2431, UX-2432 | blind HOLD: 6 green mutants, a vfork flake, a storm that accepted a lost status (fixed) | 666k | 70 | 278.3 m | $1.15 |
| breaker | opus-5-6 | high | UX-1931 | code pass, bst 2.8.2: 0 new Highs, 3 Mediums, Lows; UX-2530 | 240k | 72 | 268.5 m | $4.39 |
| breaker | opus-5-6 | high | UX-1931 | fix pass: 0 new Highs, 1 the base has too, 3 Mediums (fixed) | 159k | 29 | 23.4 m | $1.99 |
| breaker | opus-5-6 | high | UX-1931 | second fix pass: 0 Highs, 2 new Mediums (fixed), UX-2531 | 133k | 23 | 18.4 m | $1.56 |
| session | opus-5-6 | unknown | UX-1931 | judged, briefed, merged, fixed the last two Mediums, closed | 495k | 121 | 452.9 m | $8.02 |
| breaker | opus-5-6 | high | UX-1931 | steward's pass on 56eb6e64f and the merge: 0 Highs, 1 Medium and 1 Low (fixed) | 146k | 31 | 13.1 m | $1.71 |
| breaker | opus-5-6 | high | UX-1931 | Codex's two log fixes on b9794d2fe: 0 Highs, 1 Medium main has too (UX-2657), 2 Lows | 89k | 26 | 15.5 m | $1.07 |
| general-purpose | opus-5-6 | unknown | review 55 | ten statements fixed, UX-2655 and UX-2656 filed | 515k | 35 | 121.4 m | $3.62 |
