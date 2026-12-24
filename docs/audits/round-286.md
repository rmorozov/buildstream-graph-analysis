# Round 286 - the recording hook no longer hangs or ends a program that shares its storage or traps its own calls

Run on 2026-12-24 on `claude/project-thread-i2onsc`, base main `b52d00810`. Lane K2 of the batch Ruslan chose on 2026-12-24: the
six rows round 280 and CI left open in `tools/native_trace/hook.c`.

```text
closed        UX-3084, UX-3100, UX-3101 (Medium), UX-3102 (Low)
open still    UX-3103, UX-3104 (Low): their cures were built, attacked and taken back
filed         none
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

4 CPUs, main's hook against the new one:

```text
                                                               main               here
two processes on one storage, first opens at once              14, 15 of 600 hung 0 of 1,000 hung
a handler of its own trapped call that calls `_exit(161)`      SIGSYS             161
three sharers, 2,000 relative opens each                       126 refused        0
2,592 cells of a trapping filter's handler                     -                  0 worse, 124 end better
start and end of a process, bare 1,169 us                      1,576              1,538
```

For a user: a build step that starts processes by a raw `clone`, or has a seccomp filter of its own, ends under a trace as it does without
one, and is no longer called untrusted for reads that nothing stopped. An END with no scheduler words says why.

One new risk is accepted and written in `UX-3100`: a program that puts a guard page inside its own `main`'s frame, within 16 KiB above a
coroutine that calls `_exit`, dies of the hook's reading (graded High; main does not). No real program is known to do so.

## The gates

- **Design**: v1 stood between a program and its signal handlers and went back after eight new Highs; v2 read any stack and asked the
  kernel about pages, and went back after six. v3 reads the main thread's stack alone.
- **Code**: five more breaker passes, 1, 2, 2, 1 and 1 new Highs, none left open. All seven came from the cures of the two Lows left open and
  from a write made for another process's loss: a missing frame, or a block found above, was read as proof. What stays acts on a frame
  that is there. The last answer took a write out; the pass's own programs read it, not an eighth pass.
- **Guards**: the auditor doubted seven; one had come to read nothing and is rewritten, the others are answered in `UX-3100`'s table or by a mutation.
- **Verifier**: one High that no pass and no test had met: bga's own reader stopped at the new word `sched=` and lost the command after it.
- **The hook's own tests**: 103 files, 4,188 passed and 3 failed before the last answers: two lists that name the hook's calls, updated, and
  `test_a_makefiles_own_width_under_a_relay_is_an_escape_at_its_observed_peak`, which read 16 for 15 beside a mutation run and passes alone.
- **Mutations**: 31, all red. Three branches that no guard forces are named in `UX-3100`'s Outcome.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-3100 | a design pass and six code passes: 21 new Highs, two designs dropped, one residual | 653k | 71 | 85.2 m | $7.86 |
| guard-auditor | haiku-5-5 | high | UX-3100 | seven doubtful guards, one rewritten | 145k | 32 | 9.5 m | $0.22 |
| verifier | opus-5-6 | medium | UX-3100 | one High in the log's reader, four Mediums | 288k | 31 | 19.6 m | $2.20 |
| session | opus-5-6 | unknown | UX-3100 | four rows built, falsified and closed | 633k | 158 | 111 m | $14.18 |

## Breaker Lows

- low · `tools/native_trace/hook.c` · unrun-mode · a program started through the loader by name keeps `UX-3101`'s race, on main too · `ld-linux-x86-64.so.2 ./y sharers 2 0: 4 of 40 hung, main 4`
