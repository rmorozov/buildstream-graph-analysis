# Round 332 - a capture stops in seconds and leaves nothing behind

Run on 2026-12-26 on `claude/project-thread-66zkr2`, base main `b5cf94805`. The third lane of the second cleanup batch: a Ctrl-C, a closed terminal or a `SIGTERM` at any moment of a capture, and what stays after it.

```text
closed        UX-3772 (an output that nobody reads), UX-3773 (a Ctrl-C lost, doubled or held), UX-3774 (what a signal leaves behind)
filed, open   none; UX-3880..UX-3899 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What a reader sees

```text
                                                   main                               this round
a Ctrl-C as a dash script starts a step            lost at times, whole grace         told again
`bst` hung after a Ctrl-C, grace 300 s             the whole grace                    21.3 s, and said
the terminal closed over a script's `bst`          20.2 s of a 20 s grace             1.3 s
the same over a capture inside a capture           the whole grace                    seconds
a samples FIFO that nobody reads                   hangs, two Ctrl-C do not end it    6.6 s to 6.8 s, named, exit 1
`bga view` of a bundle, SIGTERM or SIGHUP          its unpacked copy stays            nothing left, the signal's status
a Ctrl-C before the build began                    an empty snapshot stays            nothing left
a Ctrl-C while a bundle is loaded a second time    a file of the capture emptied      nothing written
```

`bst` is BuildStream 2.8.2. Its own stop was let run in every case measured: a slow download, a sandbox deaf to signals, and a push at 20 kB/s, 1 kB/s and 200 B/s each kept the summary.

## The real builds, again

Run again on 2026-12-26 on this round's head and on main `24a3b8fce` (4 cores, `bst` 2.8.2 and its own `buildbox-casd`, a static busybox 1.36); the two scripts beside this file build their own projects.

```text
$ S=docs/audits/data/round-332/stop_a_real_bst.py    # BST_BIN and BUSYBOX name the two programs
$ for c in download deaf push-1000 push-200 terminal; do python3 $S . $c & done; wait
deaf exit 130 after 0.3 s, stuck: no, summary: kept
download exit 130 after 0.7 s, stuck: no, summary: kept
terminal exit 129 after 1.3 s, stuck: no, summary: none
push-1000 exit 130 after 15.8 s, stuck: no, summary: kept
push-200 exit 130 after 15.9 s, stuck: no, summary: kept
$ for i in 1 2 3; do python3 $S . fetch 4; done
fetch exit 130 after 0.3 s to 0.9 s, stuck: no       7 of 12, the summary kept in 2
fetch exit 130 after 20.2 s to 21.3 s, stuck: said   5 of 12, no summary; the default grace, 300 s
$ BGA_INTERRUPT_GRACE_SECONDS=20 python3 $S MAIN terminal
terminal exit 129 after 20.3 s, stuck: no, summary: none
$ for i in 1 2; do BGA_INTERRUPT_GRACE_SECONDS=30 python3 $S MAIN fetch 4; done
fetch exit 130 after 0.3 s to 0.9 s, stuck: no       5 of 8, the summary kept in 3
fetch exit 130 after 30.1 s to 30.4 s, stuck: no     3 of 8, the whole grace, the summary kept in 1
$ S=docs/audits/data/round-332/interrupt_a_dash_step.py
$ for c in step trap trap busy; do python3 $S . $c 50 & done; wait
step: 1250 stops, told again {'sleep 5': 12, '': 3}, 1 still running
trap: 118 stops, told again {'sleep 5': 1}, 0 still running
trap: 118 stops, told again {}, 0 still running
busy: 118 stops, told again {}, 0 still running
$ for c in trap busy sub bash; do python3 $S . $c 40 & done; wait
sub: 679 stops, 0 told again, 0 still running
bash: 85 stops, 0 told again, 0 still running
```

The `sleep 5` told under `trap` is the step that lost the signal, not the cleanup. The pushes took 20.0 s in the first run and 15.8 s here; `bst` gives `buildbox-casd` 15 s of either.

## Budgets raised, for the owner's veto

- `tools/bst_run_wrapped.py` 1716 to 1782 lines, `tools/bst_native_build_tracer.py` 15022 to 15076, `bga/refusal.py` 213 to 247, `tools/bga_snapshot.py` 2487 to 2502 and its longest function 317 to 319, `bga/run_store.py` 1058 to 1072, `bga/bundle.py` 1225 to 1235,
  `tools/process_tree.py` 453 to 458 and its longest function 34 to 38; new: `tools/stop_looks.py` 188, `bga/scratch.py` 78 (`tests/quality_reference.json`).
- The selector's widest module 308 to 309 files of 1,338 (`tests/unit/test_the_loop_stays_fast.py`).

## Checks

- **Breaker**: one pass on the design, two High, closed before any code; six on the code, no High, three Medium and twenty Low, closed or answered in the three rows but four, below.
- **Verifier**, guard auditor too: three rows held, on the lint gate, on a refusal into a reset connection (a traceback, closed) and on traffic that `/proc/PID/io` does not count (measured on a real push, no case of `bst`'s); 15 of its
  mutations stayed green, twelve are red now. Three are read and not run: a shim and an inner capture judge their own `bst`, and init is an heir in the kill step.
- **Mutations**: 80 over the three rows, each red over a green baseline.
- **Tests**: the affected files, 9,244 cells, then 2,004 for the last fixes; the reds were one fault of the round, closed, and records that were not fetched.
- **Lows**: 9 end as fixed, 18 as dropped with the reason (`docs/backlog/low-ends/round-332.md`).
- **Not measured**: a real `bst` that waits longer than 20 s for a socket alone; none was found.

## Breaker Lows

- low · `tools/bst_native_build_tracer.py` · identity · stops · a second `--jobserver` or `--diagnose` capture to `/dev/stdout` is refused, naming a file neither writes, round 327's lock · `run --jobserver 2 P /dev/stdout, twice at once`
- low · `tools/stop_looks.py` · ordering · interrupt · a fork in progress as the signal goes out gets its pid after `after` is read, so the step is never looked at: 1 of 508 stops · `SIGINT 2 to 10 ms into a dash loop before "sleep 5"`
- low · `tools/bst_native_build_tracer.py` · signal · mixed-files · `_Workers.close()` cut in its cleanup leaves `.bga-shards-*` in the run directory, on main too · `SIGINT as close() begins in bga snapshot of a log over 64 MiB`
- low · `tools/bst_native_build_tracer.py` · signal · message · report workers print tracebacks at a terminal's Ctrl-C, on main too · `SIGINT to the group during the report of a log over 64 MiB`

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | - | UX-3772, UX-3773, UX-3774 | on the design: two High, nine Medium, all closed before the code | 142k | 31 | 40.1 m | $1.78 |
| breaker | opus-5-6 | - | UX-3772, UX-3773, UX-3774 | on the code: no High, two Medium, five Low, closed or answered | 128k | 29 | 9.3 m | $1.60 |
| verifier | sonnet-5-6 | - | UX-3772, UX-3773, UX-3774 | three held; one fault of the code, closed; 15 green mutations | 318k | 44 | 23.5 m | $1.61 |
| breaker | opus-5-6 | - | UX-3772, UX-3773, UX-3774 | on the fixes: no High, one Medium that main has too, four Low, all closed | 120k | 24 | 12.0 m | $1.37 |
| breaker | opus-5-6 | - | UX-3772, UX-3773, UX-3774 | on the head joined with round 327: no High, three Low, one closed, one filed, one contrived | 143k | 29 | 10 m | $1.59 |
| breaker | opus-5-6 | - | UX-3774 | on the handlers' lifetime: no High, three Low closed, two that main has too left | 63k | 20 | 33.3 m | $0.78 |
| breaker | opus-5-6 | - | UX-3773 | on the late step's look: no High, two Low, both contrived and dropped | 84k | 18 | 12.4 m | $1.27 |
| breaker | opus-5-6 | - | UX-3773 | on the look during an exec and the join with round 331: no High, three Low, on main too, filed | 114k | 24 | 12.2 m | $1.29 |
| session | opus-5-6 | - | UX-3772, UX-3773, UX-3774 | designed, built, measured, closed | 896k | 243 | 147.5 m | $18.41 |
