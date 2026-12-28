# Round 285 - a script-run capture stops cleanly

Run on 2026-12-24 on `claude/project-thread-jw357r`, base main `68951f237`. Lane S2 of the batch chosen on 2026-12-24: seven rows
that rounds 269 and 281 left open on how `bga capture run -- script` ends; six are closed.

```text
closed        UX-2963, UX-3081, UX-3082 (Medium), UX-2960, UX-2961, UX-2965 (Low)
filed         UX-3231, UX-3232 (Medium), UX-3230 (Low), open; all on main too
left open     UX-2962 (Low): its fix was taken out
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

4 CPUs, real BuildStream 2.8.2 in a venv, bubblewrap and busybox, three elements building at once. One line is one capture of a script:
each element sleeps five times 10 s, a signal to `bga` 0.5 s after three FUSE mounts are up, then the seconds to its exit, and what holds the
capture's tag or lies under its cache. The command, `TREE` main's or this one:

```text
$ [ACT=int|term|stopshim,int|none] [BG=1] [BGA_INTERRUPT_GRACE_SECONDS=N] python3 p.py TREE CELL
                                                    main                              here
deaf2: `trap '' INT TERM`, Ctrl-C                   18.0 s, 3 dead mounts             18.0 s, 0 mounts
deaf3: and HUP too                                  still running at 45 s             18.0 s, 0 mounts
path_load: SIGTERM as a `bst` by path loads         12.2 s of a 12 s grace            1.6 s
hears, its shim stopped by SIGSTOP, Ctrl-C          36.2 s, a grace of 6 s            0.3 s, with the summary
leftbg: `bst build &`, the script ends              exit 0 at 2.9 s, 17 processes     the same: the owner's choice
                                                    and 3 mounts of the build go on
```

The 18 s are `bst`'s own: with no bga it takes 15.8 s to stop under such a script and leaves its servers and mounts.

For a user: a Ctrl-C reaches the build whatever the script ignores, and leaves neither processes nor mounts. A script that ends while
its `bst build &` runs still ends the capture with exit 0 and a partial report (`UX-2960`): the wait for that build was built and
measured, the owner chose on 2026-12-24 to leave the case as it is, and the wait was taken out again. The guide now says what happens.

## The gates

- **Design and prototype**: one breaker pass, eight attacks, two new Highs (a keeper's `bst` told twice; a `statvfs` that never returns).
- **Code**: the second pass found no new High. Its four Mediums are fixed (a program that embeds the entry stayed deaf; `python3 -sP` in
  the first line of `bst`; a next step by `exec` told; a noisy job hid the build's end), and two of its Lows.
- **Advisor**: the owner asked for a second model's view of the wait (`UX-2960`). It got the three options with no recommendation and
  chose the wait; the owner chose otherwise. The code that came out was read by the guards, a real `bst` on both trees and the
  mutations, not by a further pass.
- **Verifier** (the writer's model, in a worktree): six rows held, `UX-2963` did not. Two defects fixed: a step already running whose
  argument ends in `/bst` was stopped, and a wrapper named `bst` in a group of its own cost the real one a second SIGINT. Two Lows: one
  fixed, one accepted (`UX-2965`).
- **Code, pass 3**, on those answers: no new High. Two Mediums (a `tee` in the group of a `bst` was ended, and real `bst` then hung; two
  `bst`s in one group) had one answer, fewer lines than before: a `bst` found by its path is told alone. That answer was read by its
  guard, the pass's own cells and a real `bst`, not by a fourth pass.
- **Codex**, on `6cc878ad3`: one P2, held (`UX-2963`): a script deaf to SIGINT that comes to its next `bst` by `exec` within 1 s of a Ctrl-C
  had that step stopped, where main lets it finish.
- **The steward's breaker**, on the merge with PR 507: one new High (`UX-2963`: on a terminal a `bst` under `timeout` was asked a question
  nobody answered, and 9 processes stayed stopped), two Mediums (`UX-2962`: exit 0 over a cut log; Codex's case half closed), one Low.
  The answer is less code: only a `bst` in the script's own group, that is one at the press, off a terminal, is told; `UX-2962` is open again.
- **Code, pass 4**, on that answer: no new High. One Medium, fixed: bga with one output off the terminal and a script that joins its two still
  got the question. A Low is below; another, that `trap '' INT TERM` takes 19 s where main left 3 mounts at 10 s, is `bst`'s own 15 s.
- **Mutations**: 32, all red (`mut.py`).

## Breaker Lows

- low · `tools/bst_run_wrapped.py` · ordering · interrupt · a `bst` by its path that sets its handler between the stop's look and the group's signal gets two SIGINTs, forced by a 0.6 s pause only; a direct one on main reads the same · `b4.py TREE race`
- low · `tools/bst_run_wrapped.py` · failed-write · hangs · with stderr full and unread one SIGTERM ends the build in 2 s and the capture is still there at 70 s, on main too · `ERR=block SIG=15 cells.py TREE bg_wait`
- low · `tools/bst_run_wrapped.py` · signal · interrupt · `timeout --foreground bst` and `exec timeout bst` pass a Ctrl-C on beside ours, so that `bst` sees two, on main too · `cells.py TREE exec_timeout_shw`

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-2963 | design and prototype: two new Highs, four Mediums, two Lows, all answered | 144k | 31 | 39.9 m | $1.81 |
| advisor | fable-5-2 | unknown | UX-2960 | chose the wait at 80%, asked for the status line and the refused-lock line | 65k | 4 | 0.8 m | $0.77 |
| breaker | opus-5-6 | high | UX-2963 | code pass 2: no new High, four Mediums fixed, four Lows | 140k | 31 | 24.8 m | $1.67 |
| verifier | opus-5-6 | high | UX-2963 | six rows hold, one did not: two Mediums and a Low fixed, one Low accepted | 132k | 39 | 65.5 m | $1.69 |
| breaker | opus-5-6 | high | UX-2963 | code pass 3, the answers alone: no new High, two Mediums and a Low fixed | 90k | 19 | 83.8 m | $1.02 |
| breaker | opus-5-6 | high | UX-2963 | code pass 4, the reduced stop: no new High, one Medium fixed, two Lows | 135k | 40 | 87.9 m | $1.74 |
| session | opus-5-6 | unknown | UX-2963 | six rows closed, one tried and left open; UX-3230..3232 filed | 908k | 262 | 231.1 m | $19.15 |
