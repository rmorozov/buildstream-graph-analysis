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

## Budgets raised, for the owner's veto

- `tools/bst_run_wrapped.py` 1716 to 1782 lines, `tools/bst_native_build_tracer.py` 14600 to 14654, `bga/refusal.py` 213 to 247, `tools/bga_snapshot.py` 2487 to 2502 and its longest function 317 to 319, `bga/run_store.py` 1058 to 1072, `bga/bundle.py` 1225 to 1235,
  `tools/process_tree.py` 453 to 458 and its longest function 34 to 38; new: `tools/stop_looks.py` 155, `bga/scratch.py` 78 (`tests/quality_reference.json`).
- The selector's widest module 305 to 306 files of 1,332 (`tests/unit/test_the_loop_stays_fast.py`).

## Checks

- **Breaker**: one pass on the design, two High, closed before any code; four on the code, no High, three Medium and fifteen Low, closed or answered in the three rows but one, below.
- **Verifier**, guard auditor too: three rows held, on the lint gate, on a refusal into a reset connection (a traceback, closed) and on traffic that `/proc/PID/io` does not count (measured on a real push, no case of `bst`'s); 15 of its
  mutations stayed green, twelve are red now. Three are read and not run: a shim and an inner capture judge their own `bst`, and init is an heir in the kill step.
- **Mutations**: 73 over the three rows, each red over a green baseline.
- **Tests**: the affected files, 9,244 cells, then 2,004 for the last fixes; the reds were one fault of the round, closed, and records that were not fetched.
- **Lows**: 9 end as fixed, 18 as dropped with the reason (`docs/backlog/low-ends/round-332.md`).
- **Not measured**: a real `bst` that waits longer than 20 s for a socket alone; none was found.

## Breaker Lows

- low · `tools/bst_native_build_tracer.py` · identity · stops · a second `--jobserver` or `--diagnose` capture to `/dev/stdout` is refused, naming a file neither writes, round 327's lock · `run --jobserver 2 P /dev/stdout, twice at once`

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | - | UX-3772, UX-3773, UX-3774 | on the design: two High, nine Medium, all closed before the code | 142k | 31 | 40.1 m | $1.78 |
| breaker | opus-5-6 | - | UX-3772, UX-3773, UX-3774 | on the code: no High, two Medium, five Low, closed or answered | 128k | 29 | 9.3 m | $1.60 |
| verifier | sonnet-5-6 | - | UX-3772, UX-3773, UX-3774 | three held; one fault of the code, closed; 15 green mutations | 318k | 44 | 23.5 m | $1.61 |
| breaker | opus-5-6 | - | UX-3772, UX-3773, UX-3774 | on the fixes: no High, one Medium that main has too, four Low, all closed | 120k | 24 | 12.0 m | $1.37 |
| breaker | opus-5-6 | - | UX-3772, UX-3773, UX-3774 | on the head joined with round 327: no High, three Low, one closed, one filed, one contrived | 143k | 29 | 10 m | $1.59 |
| breaker | opus-5-6 | - | UX-3774 | on the handlers' lifetime: no High, three Low closed, two that main has too left | 63k | 20 | 33.3 m | $0.78 |
| session | opus-5-6 | - | UX-3772, UX-3773, UX-3774 | designed, built, measured, closed | 896k | 243 | 147.5 m | $18.41 |
