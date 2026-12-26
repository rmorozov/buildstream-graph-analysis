# Round 304 - a capture of a script stops cleanly

Run on 2026-12-24 on `claude/project-thread-qox57q`, base main `e727d6603`. Ruslan picked this lane, how a script-run capture stops, from the
backlog overview.

```text
closed        UX-3231, a script's `bst build` in a group of its own hears one SIGINT
              UX-3232, a stopped script capture on a terminal leaves no frozen job
              UX-3230, a stderr nobody reads holds a stop for seconds
              UX-2962, a recorder killed after its build ended leaves it finished
              UX-3432, a Ctrl-C that Python drops is raised again
              UX-3434, a stop signals before it writes
filed, open   UX-3520, a terminal that closes; UX-3521, a sandbox left under `timeout`; UX-3522..UX-3539 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What a user sees

```text
real BuildStream 2.8.2                                main                    this round
`timeout 600 /path/bst build`, Ctrl-C, no terminal    the grace, no summary   1.4 s, the summary
`/path/bst build` on a terminal, SIGTERM              7.2 s, 9 jobs frozen    1.0 s, nothing left, the summary
the same, one Ctrl-C without an answer                7.1 s, 9 jobs frozen    5.3 s, nothing left (a grace of 5 s)
```

The grace is 300 s by default. On a terminal a Ctrl-C stays BuildStream's own question, as before: bga answers it only after a SIGTERM or SIGHUP.

One behaviour changes for the user: `trap '' INT; timeout 60 /path/bst build` has that build stopped at a Ctrl-C off a terminal, where on main it ran
on for the grace (`UX-3231`, attack 3).

## Checks

- **Breaker, four passes**: 2 Highs, 1, 1 and none. After the second with a new High the architect took the design back (`UX-1905`): bga reads who has
  asked off BuildStream's own stopped jobs, and no longer predicts it.
- **Verifiers**: Haiku held `UX-2962` (the pipe's end was not noted), Opus held `UX-3231` (a `bst` that fetches asks with no job stopped). Both fixed.
- **Guard audit**: one clause that proved nothing removed, six bounds loosened for a loaded runner.
- **Mutations**: 45, all red; the tables are in the Outcomes.
- **CI**: one new cell red in two jobs: the capture and its shim raced to the kill step, on main too (`UX-3232`, attack 12). The capture waits longer now.
- **Storm**: 1000 runs of random stops, none wrong.
- **Not measured**: a BuildStream other than 2.8.2; the rigs are `/mnt/project-files/laneD-round-304/`, outside the repository.

## Breaker Lows

- low · `tools/bst_run_wrapped.py` · ordering · interrupt · a wrapper named `bst` under `timeout` is cut in its cleanup when its `bst` ended before the Ctrl-C · `wpost_sh`
- low · `tools/bst_run_wrapped.py` · identity · message · a wrapper that runs itself again with the same arguments is told as the build · `wself`

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | the six rows | 2 Highs, both fixed | 155k | 35 | 19.2 m | $2.05 |
| breaker | opus-5-6 | high | the six rows, second pass | 1 High, fixed | 122k | 43 | 19.5 m | $1.84 |
| architect | opus-5-6 | high | UX-3231, UX-3232 | a simpler design | 73k | 15 | 3.7 m | $0.68 |
| breaker | opus-5-6 | high | the six rows, third pass | 1 High, fixed | 115k | 38 | 18.8 m | $1.52 |
| guard-auditor | haiku-5-5 | high | the six rows | one vacuous clause, six tight bounds | 66k | 21 | 4.6 m | $0.03 |
| verifier | haiku-5-5 | high | the six rows | HOLD on UX-2962, fixed | 112k | 34 | 8.1 m | $0.11 |
| verifier | opus-5-6 | high | the six rows | HOLD on UX-3231, fixed | 164k | 40 | 17.4 m | $2.03 |
| breaker | opus-5-6 | high | UX-3231, fourth pass | 1 Medium fixed, 2 Lows | 93k | 24 | 17.7 m | $1.03 |
| session | opus-5-6 | unknown | the six rows | designed, built, measured | 803k | 191 | 171.2 m | $15.89 |
