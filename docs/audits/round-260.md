# Round 260 - the user's desktop and host (lane H)

Run on 2026-12-23 on `claude/project-thread-tshsw4`, base main `bc803a00b`, main `a1ac67596` merged in. Ruslan chose lane H from
the third robustness batch.

```text
closed        UX-2530 (Ctrl-C under GNOME), UX-2531 (a capture inside a capture), UX-2554 (a noexec temp dir), UX-2552 (husks of a
              refusal), UX-2633 (an old samples file), UX-2684 (a samples file refused mid build), UX-2715 (class C text)
filed         UX-2800, UX-2801, UX-2802 (Low), UX-2803 (Medium, on main too)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

BuildStream 2.8.2, gnome-session-inhibit 46.0 and systemd-inhibit over a mock bus, 4 CPUs:

```text
                                        main                               here
Ctrl-C under both inhibitors            no Pipeline Summary, bst swept     its own summary, exit 130 after 0.3 s, nothing left
the bus refuses the lock                exit 1, no build                   exit 0, a line names the lock that is missing
a capture inside a capture              no build in 60 s                   exit 0 in 4.2 to 4.6 s, both logs hold the build
Ctrl-C, that one under `timeout 900`    -                                  both summaries, exit 130 after 0.5 to 0.7 s, nothing left
a plain build, no `--inhibit`           -                                  the same exit codes, line counts and report as main's
```

For a user this changes: a refused inhibitor no longer stops the build; `--cpu-samples` or `--host-samples` that cannot be written
exits 1; `bga wrap` over a script exits 2 before the build when nothing runs from the temp dir.

## The gates

- **Design**: one breaker pass, 20 attacks, answered in the Decisions before the build.
- **Verifiers**: two, blind to each other. The wider one found a Ctrl-C that missed an inner capture under `timeout`, two red tests and
  seven thin guards; every one answered.
- **Code**: four breaker passes. The first found a new High (nested captures killed together left stopped processes) and three
  Mediums, the second four Mediums in the answers; all are answered. The third and the last found no new High.
- **After the pull request opened**: CI's real builds found UX-2715 refusing an ordinary export; Codex, on lane W's joined head, found
  an old samples file read after a Ctrl-C in the wait for a lock (UX-2633). Both are fixed here, each with a guard.
- **Mutations**: 56, each red but one, which is equivalent (`UX-2531`'s Outcome).

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-2531 | design pass: 20 attacks, answered before the build | 136k | 28 | 27.4 m | $1.44 |
| verifier | haiku-5-5 | high | UX-2531 | blind: six rows hold, UX-2633 in part | 195k | 79 | 21 m | $0.56 |
| verifier | opus-5-6 | high | UX-2531 | two red tests, a Ctrl-C that missed an inner capture, seven thin guards; all answered | 490k | 42 | 33.3 m | $3.79 |
| breaker | opus-5-6 | high | UX-2531 | first code pass: one new High, three Mediums; all answered but UX-2683's | 259k | 76 | 45.8 m | $4.51 |
| breaker | opus-5-6 | high | UX-2531 | second and third code passes: no new High, four Mediums answered, three rows filed | 344k | 43 | 52 m | $3.38 |
| session | opus-5-6 | unknown | UX-2531 | seven rows shaped, built, falsified and closed; three filed | 888k | 210 | 157.1 m | $17.35 |
| breaker | opus-5-6 | high | UX-2633 | the answer to Codex: no new High, one older Medium filed | 107k | 21 | 4.8 m | $1.08 |

## Breaker Lows

- low · `tools/bst_native_build_tracer.py` · unrun-mode · message · an inner capture without a log hides the outer shim's own lines from the terminal; its log has them · `--inhibit refused, inner -- bst build with no --wrapped-log`
- low · `tools/bst_native_build_tracer.py` · signal · interrupt · a Ctrl-C while a sleep lock is waited for is told as a partial build, though none began · `SIGINT 1 s into a hanging inhibitor`
- low · `tools/jobserver/bst_patch.py` · unrun-mode · stops · an inner `--bst-patch jobserver` is refused inside a wrapped capture · `bga capture run -- sh -c 'bga capture run --bst-patch jobserver ...'`
- low · `tools/bst_run_wrapped.py` · signal · interrupt · an inner capture the script did not wait for gets 2 s to stop, not the grace, once the script is gone · `bga capture run -- a.sh &, bst by its path, 5 s to stop, one Ctrl-C`
- low · `tools/bst_native_build_tracer.py` · failed-write · mixed-files · a capture refused after its log was emptied and before its build loses the earlier log; a snapshot whose log's first line is refused is kept · `ENOSPC as the pool opens; .bga/runs filled to its last block`
- low · `tools/bst_native_build_tracer.py` · signal · hangs · a samples path that is a FIFO without a reader hangs the capture and no Ctrl-C ends it; main does the same · `mkfifo f; --cpu-samples f`
- low · `tools/bst_native_build_tracer.py` · failed-write · message · a refused samples open is not said when the pool then fails to open · `EROFS on both samples files, ENOSPC as the pool opens`
