# Round 271 - the sandbox daemons and the hook's block writes (lane D)

Run on 2026-12-23 on `claude/project-thread-40v1hy`, base main `cdebc236c`. Ruslan chose lanes S, F and D from the robustness
batch; this is D, and it stays out of the tracer.

```text
closed        UX-2752 (a wrapped buildbox-casd), UX-2685 (unnamed fuse CPU said), UX-2680 (a refused block), UX-3000 (a full disk
              under the path table)
filed         UX-3000 (High, closed here), UX-3002, UX-3003, UX-3004 (High, on main too), UX-3001, UX-3005, UX-3006 (Medium), UX-3007 (Low)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

BuildStream 2.8.1, 4 CPUs; the hook's rows on tmpfs, `cat` under it:

```text
                                               main                         here
casd run by `timeout 600 buildbox-casd`        casd -, fuse -, unread 0     casd 0.03 s, fuse 0.89 s, unread 0.03 s
a block of paths refused, then space           unique=0, element whole      the path logged by the next process, element cut by 1
the path table on a full tmpfs                 Bus error, exit 135          exit 0
1,500 processes at 8 at once, wall             2.50 2.39 2.38 s             2.49 2.45 2.48 s
```

For a user this changes: `--trace-opens` on a full disk costs the reading and not the build step, and `unread_us` covers daemons
behind a wrapper of any name.

## The gates

- **Design**: one breaker pass, eleven attacks. Three new Highs turned the first design, a bit set with `chmod`, into a file.
- **Guards**: the auditor found two cells that ran in no CI step (now in the root step) and no cell for a wrapper that works.
- **Code**: three breaker passes. The first found a new High (a step on an 8 KiB signal stack died), the second none and two
  Mediums, of which one is fixed and one errs up (`UX-2752`'s Deviation). The third read that fix alone and found nothing new.
- **Mutations**: 31, in the four Outcomes. All red but the flag on the hook's private copy, which `UX-2680` says has no guard.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-2680 | design pass: three new Highs; the bit became a file | 71k | 14 | 27.3 m | $1.05 |
| guard-auditor | haiku-5-5 | high | UX-2680 | two cells ran in no CI step, a busy wrapper had no cell; both answered | 77k | 13 | 38.2 m | $0.03 |
| breaker | opus-5-6 | high | UX-2680 | first code pass: one new High, three new Mediums; answered or residual, two rows filed | 113k | 23 | 44 m | $1.60 |
| breaker | opus-5-6 | high | UX-2680 | second code pass: no new High, two new Mediums, one fixed, five Lows | 100k | 23 | 55.4 m | $1.29 |
| session | opus-5-6 | unknown | UX-2680 | four rows built, falsified and closed; seven filed | 444k | 80 | 40.6 m | $7.90 |
| breaker | opus-5-6 | high | UX-2752 | third code pass: the answer holds; one older Medium filed, one Low | 53k | 9 | 10.3 m | $0.70 |

## Breaker Lows

- low · `tools/native_trace/hook.c` · capacity · message · one refusal is said on every block of a process tree that started with no table · `a shell started on a full tmpfs, freed, 20 subshells: cut 41`
- low · `tools/native_trace/hook.c` · capacity · stops · the smallest signal stack a step survives on is 7,456 bytes, 7,328 on main · `a handler that _exits on a 7,400-byte sigaltstack`
- low · `tools/native_trace/hook.c` · unrun-mode · stops · the first hooked process dies under an inherited filter that kills on `fallocate`; main dies on `ftruncate` · `static launcher, filter, exec cat: exit 159`
- low · `tools/native_trace/hook.c` · capacity · stops · each window takes 1 MiB more address space · `ulimit -v 5000: works on main, 6250 here`
- low · `tools/native_trace/hook.c` · scale · slow · every process writes every path where the file system has no `fallocate` · `ramfs, 200 cat: 400 path lines against 2`
- low · `tools/sandbox_daemons.py` · ordering · wrong-figure · a fuse that execs another name in the last gap has its children neither read nor said · `PR_SET_NAME between the last tick and close()`
