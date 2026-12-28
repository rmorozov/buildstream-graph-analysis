# Round 280 - a path the hook saw opened is in the log, or the log says one was lost

Run on 2026-12-23 on `claude/project-thread-to3unm`, base main `9e0bfe06b`. Lane K of the fifth robustness batch: the four rows round
274 left open in `tools/native_trace/hook.c`, and an older one with the same cause.

```text
closed        UX-3010, UX-3011, UX-1786 (Medium: opens lost unsaid), UX-3012, UX-3013 (Low)
filed         UX-3100, UX-3101 (Medium, on main too), UX-3102, UX-3103, UX-3104 (Low), open
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

4 CPUs; paths whose `open` returned, against the reader's:

```text
                                                     main                        here
a timer whose handler jumps, 60,000 opens            44,230 to 58,746 lost       0
two processes on one thread-local storage, 20,000    1,031 and 11,736 lost       0
a child killed in the hook, 100 runs                 creator silenced in 37      0
signal stack a relative open needs                   7,488 bytes                 384
example 06, paths, blocks, wall of 2 runs            2,067, 1,086, 43.4 39.2 s   2,067, 1,086, 47.3 29.8 s
```

For a user: declared-vs-used no longer calls a dependency unused because a program that takes signals, or one started by a raw
`clone`, lost its reads; and where a read is still lost the element says so. `bga doctor` names the system calls a step's own
filter must allow. A new relative path costs 0.4 us more, an absolute one 0.1.

## The gates

- **Design**: one breaker pass, twelve attacks, four new Highs. The first two answers to them each ended a program that main does
  not (code passes 2 and 3), so the Decision went back twice (`UX-1905`): v4 asks the kernel nothing new.
- **Code**: five breaker passes, 2, 4, 4, 4 and 1 new Highs, none left open. From the third on each needs a step with a seccomp filter
  of its own that traps, and a handler that opens files or forks; two Mediums of the third did not (a program that owns `memcpy`
  or `memset`). The last answer, one constant, was read by its guard and the pass's own reproducers, not by a sixth pass.
- **Codex**: one Medium, met by no pass: the constructor ran the program's own `memcpy` before it was ready, with opens off too
  (`UX-3010`'s 37). The hook calls none now; a breaker on that diff found no new High. Its second
  read found `newfstatat` under the wrong heading in the doctor's list (`UX-3013`): the guard's program met its filter after the hook's start.
- **Guards**: the auditor questioned three of eighteen; all three were tightened. One test met a new loss by itself, on a
  loaded machine (`UX-3010`'s 30).
- **The whole suite** before that answer: 24,480 passed, 1 failed, 214 skipped in 37:54; the one reads this document's first commit, so
  it is green only after it (`BGA_SKIP_SELECTOR=1` for that commit alone).
- **The hook's own tests**: 145 files; the runs found two tests that read the hook's calls (`close(-1)`, one descriptor more).
- **CI** ran that file 30 times under load and met an old race in its helper, once: `_kill_at` wrote a kill down after the send, so
  a target's end read 16 us before its kill. Written before it now; with 50 ms put after the send the old order is red, the new green.
  Then a new cell of this round's own, once: its main thread was under the filter too, where libc's own `rt_sigprocmask` traps, and
  two handlers that open at once end the program on main as well (300 us put in the append: 299 of 300 on both). Its thread alone is now.
- **Mutations**: 43, all red but one that nothing claims (libc's `snprintf` in END, outside a small stack).

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-3010 | design pass: four new Highs, answered in v2 of the Decisions but one residual | 96k | 16 | 16.1 m | $1.42 |
| breaker | opus-5-6 | high | UX-3010 | code passes 1 and 2: two and four new Highs; the Decision went back | 239k | 23 | 14.4 m | $2.37 |
| guard-auditor | haiku-5-5 | high | UX-3010 | three of eighteen read a proxy; tightened | 125k | 30 | 5.7 m | $0.16 |
| breaker | opus-5-6 | high | UX-3010 | code pass 3: four new Highs, two Mediums, all fixed | 126k | 23 | 8.2 m | $1.57 |
| breaker | opus-5-6 | high | UX-3010 | code passes 4 and 5: four and one new Highs, two Mediums; all fixed but one residual; UX-3101 filed | 354k | 50 | 33.3 m | $3.76 |
| session | opus-5-6 | unknown | UX-3010 | five rows built, falsified and closed; five filed | 998k | 268 | 144 m | $23.13 |
| breaker | opus-5-6 | high | UX-3010 | review fix: no new High; two Lows, on main too | 69k | 18 | 80.3 m | $0.75 |

## Breaker Lows

- low · `tools/native_trace/hook.c` · signal · lost-data · two jumps out of blocks from successively deeper frames refuse every block from a deeper one, said by `dropped` · `det.py mode 1: 192 of 200 lost, main 200 unsaid`
- low · `tools/native_trace/hook.c` · identity · lost-data · a fork child that opens only in a trapped call's handler and exits there loses it unsaid without a sandbox table · `det.py mode 2: 200 of 200, main the same`
- low · `tools/native_trace/hook.c` · scale · slow · an SA_NODEFER handler on a stack above its thread's that opens K files at each trap does K^3 of them · `K=30: 1,419,390 opens, main 390`
- low · `tools/native_trace/hook.c` · identity · lost-data · three processes on one storage refuse each other's blocks and relative opens, said by `dropped` · `61 to 161 of 6,000 paths, main 1,361 to 2,948 unsaid`
- low · `tools/native_trace/hook.c` · unrun-mode · stops · a fork child's first open under a filter that traps `kcmp` or `mmap`, with a handler that opens a file, is killed, on main too · `trap 312 abs 0 fork: exit 159`
- low · `tools/native_trace/hook.c` · unrun-mode · stops · a program that owns `strstr`, `getenv` or another libc name the hook's constructor calls, and readies it in a constructor of its own, dies at start, on main too · `tramp.py: exit 132 for 9 names, main 132`
- low · `tools/native_trace/hook.c` · unrun-mode · stops · a filter that allows `close` and kills `close(-1)` alone ends the program at END, for the hook asks that before each block; kept, for it is what keeps a trapped `close` from leaking (Codex, #502) · `exit 159, main 0`
