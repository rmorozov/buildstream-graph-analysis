# Round 286 - two processes on one storage no longer hang in the recording hook at their first opens

Run on 2026-12-24 on `claude/project-thread-i2onsc`, first on main `b52d00810`. Lane K2 of the batch Ruslan chose on 2026-12-24: the
six rows round 280 and CI left open in `tools/native_trace/hook.c`.

```text
closed        UX-3084, UX-3101 (Medium)
open still    UX-3100 (Medium), UX-3102, UX-3103, UX-3104 (Low): their cures were built, attacked and taken back
filed         none
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

4 CPUs, main's hook against the new one:

```text
                                                               main               here
two processes on one storage, first opens at once              22 of 600 hung     0 of 2,600 hung
the same under filters whose handler opens too                 40 hung            0 of 1,290
6,561 cells of filters, handlers and inherited filters         -                  0 worse
CPU of `/bin/true`, median of 3,000, alternating, opens on      2,000, 1,978 us    2,003 us
  the same, opens off (main twice: two copies of its hook)     1,862, 1,862 us    1,866 us
```

For a user: a build step that starts two processes by a raw `clone` on one storage ends under a trace. An END with no scheduler words says why,
`sched=`. A process waits only when another is in the hook's own lookup, which happens at the first call of a name.

Limit, a Low: a program that opens, raises, jumps or forks inside a `dlsym` of its own, under a deadline of 12 ms that ends it, meets it here
and not on main, for the wait can take 25 ms once (`UX-3101`, Attack 42). No real program is known to do so.

## The gates

- **Attacks**: twelve passes, 26 new Highs. Seven were spent on `UX-3100`, which read signal frames; the eighth found its last form asking for the
  mask where main asks nothing, and it came out. The ninth broke the constructor's lookups (`UX-3101`) and a new depth rule (`UX-3102`). Both
  were rebuilt as main's own code after a bounded wait. The tenth and eleventh showed that a wait turns what main refuses into what main does, and
  `UX-3102` came out. The twelfth, on the exact file that lands, found none.
- **The rule that held**: the hook does what main's does, and may only wait before it; where main would refuse, not even that.
- **Mutations**: 4 of `UX-3101`'s, all red; `UX-3084`'s are in its Outcome.
- **Verifier** and **guard-auditor** read the head of the seventh pass. The verifier's High, bga's reader stopped at `sched=`, is cured and
  guarded, and pass eight held it: 20,000 shuffled lines, two parsers.
- **The hook's own tests**: 103 files on the final code, 4,162 passed, 38 skipped.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-3100 | a design pass and six code passes: 21 new Highs, two designs dropped | 653k | 71 | 85.2 m | $7.86 |
| guard-auditor | haiku-5-5 | high | UX-3100 | seven doubtful guards, one rewritten | 145k | 32 | 9.5 m | $0.22 |
| verifier | opus-5-6 | medium | UX-3100 | one High in the log's reader, four Mediums | 288k | 31 | 19.6 m | $2.20 |
| breaker | opus-5-6 | high | UX-3100, UX-3101, UX-3102 | five more passes, each on the answer to the last: 1, 2, 1, 1 and 0 new Highs; two cures taken out, the third held | 511k | 88 | 67.8 m | $5.75 |
| session | opus-5-6 | unknown | UX-3084, UX-3100..UX-3102 | two rows built, falsified and closed; two more built and taken out | 972k | 268 | 204.6 m | $21.52 |

## Breaker Lows

- low · `tools/native_trace/hook.c` · unrun-mode · hangs · a program started through the loader by name keeps `UX-3101`'s race, on main too · `ld-linux-x86-64.so.2 ./y sharers 2 0: 4 of 40 hung, main 4`
- low · `tools/native_trace/hook.c` · ordering · slow · one CPU, a thread of FIFO 10 in the program's own `dlsym`: one of FIFO 20 that opens waits 24 ms once, not on main · `lat: 24 ms, main 0.0, 3 of 3`
