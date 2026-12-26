# Round 327 - a folder holds one build's files, and a sandbox no wrong name

Run on 2026-12-26 on `claude/project-thread-yd92jt`, base main `e9256cf33`. The third cleanup lane of the backlog overview: files of two builds in one folder, and work counted under the
wrong element.

```text
closed        UX-3752 (a capture's folder mixes builds), UX-3580 (a sandbox with one record missing), UX-3581 (a sandbox no log describes),
              UX-3582 (a tag two elements share), UX-3001 (a refused record nobody says), UX-3800 (a capture takes /dev/stdout from the machine)
filed, open   none; UX-3801..UX-3819 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What a reader sees

```text
                                          main                                  this round
an earlier capture, while a build runs    logs gone, report and run in place    all beside, under `.bga-earlier`
the same, once the build is over          sidecars of flags not given stay      gone
a capture that never began its build      invocation and argv logs gone         everything back
a second capture naming the same files    runs, and mixes                       exits 1 before its build
an analysis that was interrupted          the last report at its name           no report there
a dependency "never read"                 offered beside a lost record          the element is uncovered
a plugin's sandbox beside a cut log       counted under the cut log's element   under `unknown`
a tag two elements' names end in          counted under one of them             under `unknown`
the disk full to a sandbox's end          nothing said                          said, or exit 1 where the trace takes no line
```

Real freedesktop-sdk captures, whole: 25 of 25 and 107 of 107 sandboxes named, as on main. With one element's log lost: 510 of 575 and 10734 of 11021, 526 and 10826 on main, none
wrongly in either. The readings are `docs/audits/data/round-310/who_owns_it.py` and `docs/audits/data/round-327/by_elimination.py`. A real build of `examples/06` under `bst` 2.8.1 with
`--trace-opens` withholds nothing and leaves nothing aside.

## Budgets raised, for the owner's veto

- `tools/bst_native_build_tracer.py` 14288 to 14600 lines, its longest function 766 to 772; `tools/bst_run_wrapped.py` 1710 to 1716; `tools/native_trace/bwrap_shim.py` 2183 to 2185; the new
  `tools/capture_folder.py` 240 (`tests/quality_reference.json`).

## Checks

- **Breaker**: one pass on the design, 22 findings; six on the code. The first found that a log sent to the caller's own output deleted that file, and the same fault's older half (`UX-3800`); the second no High; the third, on the fix for Codex's finding, no High and one Medium that main has too, closed; the fourth, on the fix for the second, no High and two Mediums, closed; the fifth, on those answers, no High and three Mediums, closed; the sixth, on the hook joined with `UX-3667`, no High and one Medium that main has too, closed.
- **Verifier**, guard auditor too: three rows PASS, two held on a file that was not locked, a table and two sentences of the documents, and nine mutations that stayed green; answered.
- **Codex**, on `10f1400cc`: one finding (P2), a second capture let in through a linked `--wrapped-log`; closed in `UX-3752` with a cell. On `24a3b8fce`: one (P2), the sidecars moved aside were not locked; closed there too. On `e8af3a8e3`: none, `dev_codex_status.py 559` exits 0.
- **Lows**: eight older lines of `tracer` · mixed-files end with `UX-3752`; the six that stay wait with `UX-3774`.
- **Architecture review 71**: due at 29 closed rows, of which this round has six; no row filed, nine statements fixed.
- **Mutations**: 98, each red over a green baseline.
- **Hook**: 160 test files, 6,752 cells; the 27 failures are explained in `UX-3001`. The stack use of each hook function is main's, and the success path makes no new call.
- **Not measured**: a disk that fills at each write in turn; two captures in two network namespaces, which do not see each other's lock.

## Breaker Lows

- low · `tools/capture_folder.py` · identity · mixed-files · two captures in two network namespaces share a folder unseen · `unshare -n`
- low · `tools/capture_folder.py` · identity · mixed-files · a log link given another target while a script writes it: the next capture is refused, main ran it · `ln -sfn run2 latest`
- low · `tools/capture_folder.py` · identity · mixed-files · two hard links to one raw log are two names, so both captures run, on main too · `ln a b`
- low · `tools/capture_folder.py` · ordering · mixed-files · a link made after the lock was taken leads a second capture to the first's log, on main too · `ln -s B A`
- low · `tools/capture_folder.py` · identity · mixed-files · a log that the user names `<report>.bga-earlier` is dropped as one of ours when that report is made again · `--wrapped-log a.json.bga-earlier`
- low · `tools/native_trace/hook.c` · capacity · stops · at the fd limit a refused line calls `mknodat` with opens off too, and a filter that kills on it ends the program · `RLIMIT_NOFILE=0`
- low · `tools/native_trace/hook.c` · failed-write · lost-data · an END lost after `chroot`, or after `setuid` in a directory of root's, leaves no mark, on main too · `chroot`
- low · `tools/capture_folder.py` · failed-write · mixed-files · in a read-only directory a refused capture still empties the raw, argv and invocation logs, on main too · `chmod a-w`
- low · `tools/bst_native_build_tracer.py` · signal · mixed-files · a Ctrl-C in the analysis leaves the earlier report aside and does not say where · `kill -INT`
- low · `tools/bst_native_build_tracer.py` · signal · mixed-files · a TERM as a script with no build has its books copied writes a report and drops the one set aside; main writes over it · `kill -TERM`
- low · `tools/bst_native_build_tracer.py` · identity · mixed-files · `plane2-resource.json` is shared by each output in one directory · `--output a.json`
- low · `tools/bst_native_build_tracer.py` · signal · mixed-files · a `.extracting-*` directory that a SIGKILL left is never swept, on main too · `kill -9`
- low · `tools/bst_native_build_tracer.py` · failed-write · lost-data · an element whose only sandbox left no record is absent from the report, not named, on main too · `/dev/full`

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | - | UX-3580, UX-3581, UX-3582, UX-3001, UX-3752 | 22 findings on the design, no new High | 145k | 22 | 18.2 m | $1.42 |
| verifier | sonnet-5-6 | - | UX-3580, UX-3581, UX-3582, UX-3001, UX-3752 | PASS on three, two held; no code at fault but an unlocked file, all answered | 140k | 50 | 21.2 m | $1.06 |
| breaker | opus-5-6 | - | UX-3580, UX-3581, UX-3582, UX-3001, UX-3752, UX-3800 | two passes on the code: one new High and one on main, closed; the second no High | 381k | 39 | 35 m | $3.50 |
| breaker | opus-5-6 | - | UX-3752 | the fix for Codex's finding: no High, a Medium main has too, closed | 71k | 11 | 5.1 m | $0.79 |
| breaker | opus-5-6 | - | UX-3752 | the fix for the second finding: no High, two Mediums and a Low closed | 89k | 16 | 3.7 m | $0.84 |
| breaker | opus-5-6 | - | UX-3752 | the answers to the fourth pass: no High, three Mediums closed | 81k | 11 | 3.2 m | $0.72 |
| breaker | opus-5-6 | - | UX-3001 | the hook joined with UX-3667: no High, a Medium main has too, closed | 117k | 25 | 4 m | $1.26 |
| session | opus-5-6 | - | UX-3580, UX-3581, UX-3582, UX-3001, UX-3752, UX-3800 | designed, built, measured, closed | 936k | 194 | 88 m | $17.44 |
