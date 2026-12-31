# Round 365 - the CPU of shell scripts

Run on 2026-12-30 on `claude/project-thread-o55uyw`, base main `f3c564b37`.

```text
closed        UX-4463, UX-4464, UX-4540 (Medium)
unused        UX-4541 to UX-4559
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What changed

**A shell's own work is counted** (`UX-4463`). A `configure` runs each `$( )` in a copy of its shell, and that copy said nothing. It now says its CPU as it leaves. A real `./configure` and `make` miss 5% where they missed 13%.

**What such a copy started is configure work** (`UX-4540`). It was counted as build work, for its parent was unknown: the configure share reads 74% where it read 26%, and the kernel says 75%.

**An element that queued for a core is not called waiting** (`UX-4464`). In round 360's build of 389 elements 6 were, and none is now.

**No verdict of the review gate moves**: the 110 judged builds of three series read the same, and again with half of their bundles rewritten as the new hook would have written them.

## Checks

- **33 mutations red**, 24, 6 and 3 a row.
- **CI's musl leg** caught a crash that no local test and no agent did: a constructor's `argv` is unset under musl. Repeated in Alpine 3.12, fixed.
- **Codex** on `8fe3e32e4`: one finding, a division by 0 in the builders sweep, fixed with a test.
- **Attacks**: the design 2 High, 4 Medium, 3 Low; the code no High, 2 Medium, 4 Low. The first draft wrote for every program and ended one that shuts its child behind a seccomp filter; now shells alone do.
- **A verifier**: five stale sentences, the timeline's queries that lacked the part, an incomplete deviation. **A guard audit**: one test red by chance in 1 of 100 runs, four gaps.
- The files that build the hook, 2,264 tests, run by hand: they caught a `strcmp` in the hook's constructor that a program's own would have ended.

## Breaker Lows

- low · `tools/native_trace/hook.c` · failed-write · message · a fork's line cut short by a file limit counts as one unreadable line · `(ulimit -f 1; :) with the log just under 1 KiB`
- low · `tools/native_trace/hook.c` · identity · wrong-figure · of three pid namespaces at once in one sandbox, the last pid 1 alone keeps its forks · `three unshare -pf bash -c '(burn); true' at once`
- low · `tools/bst_native_build_tracer.py` · failed-write · wrong-figure · a written fork line with a negative time takes CPU off · `utime=-3 ... src=fork`

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-4463, UX-4464, UX-4540 | three rows closed | 662k | 151 | 72 m | $12.66 |
| breaker | opus-5-6 | - | UX-4463 | the design: 2 High, 4 Medium, 3 Low, answered before the code was final | 162k | 31 | 45 m | $1.84 |
| breaker | opus-5-6 | - | UX-4463 | the code: 0 High, 2 Medium, 4 Low | 153k | 34 | 8 m | $1.88 |
| verifier | opus-5-6 | - | the three | stale sentences, the timeline's sums, two red gates | 514k | 35 | 28 m | $3.28 |
| guard-auditor | haiku-5-5 | - | the three | one test red by chance, four gaps | 196k | 47 | 15 m | $0.52 |
