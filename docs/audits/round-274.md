# Round 274 - the hook ends no step and loses no thread's path

Run on 2026-12-23 on `claude/project-thread-40v1hy`, on top of round 271 (PR 479). Ruslan asked for the three High rows that
round filed; two older Highs came out of the attacks and are closed here too.

```text
closed        UX-3002 (`ulimit -f`), UX-3003 (threads opening at once), UX-3004 (a full btrfs), UX-3008 (a small signal stack),
              UX-3009 (a cancelled thread that leaves)
filed         UX-3008, UX-3009 (High, closed here), UX-3010, UX-3011 (Medium, on main too), UX-3012, UX-3013 (Low)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

BuildStream 2.8.1, 4 CPUs; example 06 is the cmake one, built with `--trace-opens` from a cold cache:

```text
                                               main                         here
`cat` under `ulimit -f`, log past it           SIGXFSZ, exit 153            exit 0, the refusal said
4 threads x 40,000 files, paths logged         122,000-129,000 of 160,000   160,000
a btrfs with 64 KiB left under the capture     SIGBUS, exit 135             the step's own exit
a handler opening a file on 8,192 bytes        SIGSEGV, exit 139            exit 0
a cancelled thread that calls `_exit(7)`       hangs, or exit 0             exit 7
example 06, wall, 3 and 2 runs                 42.3 36.6 38.6 s             42.0 39.2 s
example 06, paths, blocks, log                 2,067, 1,086, 1.40 MB        2,067, 1,086, 1.39-1.40 MB
```

For a user this changes: a build traced with bga ends as it would without it in these five cases, two of which need no
`--trace-opens`, and declared-vs-used no longer calls a dependency unused that only a multi-threaded program read.

## The gates

- **Design**: one breaker pass, eight attacks, one new High (the mount point on the full disk) and four new Mediums, all answered
  in the second version of the Decisions but two residuals.
- **Guards**: the auditor questioned three of nineteen. One was shown to fail by its mutation; the filter test and the btrfs
  reading are in the Deviations of `UX-3002` and `UX-3004`.
- **Code**: three breaker passes, no new High in any. The first found the cancelled thread (High, older), a window it kept and two older
  Mediums (`UX-3010`, `UX-3011`). The second found a step ended with opens off by a filter that allows no `writev`, fixed, and two
  Mediums that are residuals. The third read that fix alone and found a guard it had left red.
- **The hook's own tests**: the run of all 127 files that name the hook found what no pass did: a filter that traps the hook's
  write met a blocked SIGSYS, and the program died.
- **Codex**: one finding on PR 483, that the btrfs reading had no command or output. It was right: run again end to end, main
  faults only while the disk still takes the log's block (`UX-3004`, with the script and its output).
- **Review 58**: due at this close (27 rows since review 57); two stale statements fixed, no row filed.
- **Mutations**: 23, in the five Outcomes, all red; one of them not in every run.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-3003 | design pass: one new High, four new Mediums; answered but two residuals; UX-3008 filed | 108k | 20 | 45.9 m | $1.50 |
| breaker | opus-5-6 | high | UX-3003 | first code pass: no new High; UX-3009 (High, older), UX-3010 and UX-3011 filed | 132k | 23 | 37.5 m | $1.75 |
| guard-auditor | haiku-5-5 | high | UX-3002 | three of nineteen questioned: one shown by its mutation, two in the Deviations | 82k | 20 | 3.8 m | $0.04 |
| breaker | opus-5-6 | high | UX-3009 | second code pass: no new High, three Mediums; one fixed, two residual | 95k | 19 | 7.6 m | $1.21 |
| breaker | opus-5-6 | high | UX-3002 | third code pass: the fix holds; one guard left red, mended | 73k | 15 | 3 m | $0.68 |
| session | opus-5-6 | unknown | UX-3003 | five rows built, falsified and closed; six filed; the transcript less round 271's row | 429k | 155 | 97.2 m | $10.32 |

## Breaker Lows

- low · `tools/native_trace/hook.c` · signal · interrupt · a SIGXFSZ the program left pending for its whole process gains the hook's own beside it · `SIGXFSZ blocked, kill(getpid(), SIGXFSZ), log past the limit: 2 seen, 1 without the hook`
- low · `tools/native_trace/hook.c` · capacity · stops · a relative path opened on an 8,192-byte signal stack still ends the step, and a kept lock with no table writes a block per open · `x stack 8192 rel/a: exit 139`
- low · `tools/native_trace/hook.c` · identity · lost-data · a build with neither kcmp nor WIPEONFORK loses a raw fork child's paths · `-DHOOK_PID_ONLY -DHOOK_NO_KCMP: 250 of 275 gone`
- low · `tools/native_trace/hook.c` · unrun-mode · stops · a filter that kills `write` and allows `writev` ends a musl program that only prints · `printf under that filter: exit 159`
- low · `tools/bst_native_build_tracer.py` · scale · slow · a block of one line costs the reader four times a line of a long block · `1,000,000 paths: 5.56 s against 1.42 s`
