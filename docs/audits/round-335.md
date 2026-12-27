# Round 335 - never fail a good build

Run on 2026-12-26 on `claude/project-thread-mhzaqg`, base main `13addcc87`. Four rows where bga's own books, lines or pool cost the user a build that was good, or changed it.
They change exit codes, so the merge is Ruslan's.

```text
closed        UX-3661, 3666, 3668, 3779
filed         UX-3960, the wrappers' and the gate's own lines still wait for a full stderr; UX-3961, four Lows of the tracer that repeat
lows ended    b5c50f9, 8e1369e, by UX-3779
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What a user sees

- **A make, a link or a `bga-token run` that succeeded exits 0 where the ledger's disk filled**; it exited 1. stderr still names the tokens owed.
- **`--jobserver` on a host that refuses the pool a thread, a file or a FIFO builds without the pool** and says so; it stopped with a traceback and no build. The report has
  `jobserver_refused`. An inner `--bst-patch` that would patch bga's own shim still stops, and now names the real `bst`.
- A line of `bga-token` waits at most one second in all for a full stderr, then is dropped; it held the build for as long as nobody read.
- A flags value such as `X=run -j4` or `X=r --jobserver-auth=3,4 z` reaches a make below unchanged, relayed or gated.
- A command that `bga-token` cannot run ends with 127 where stderr's reader is gone; it was 141.

## Checks

- **Mutations**: each new guard reddened, the tables in the four task files.
- **Design attack**: no High; nine findings, five repaired before the first commit, one filed, three accepted below.
- **Two verifiers**: the four rows do what they say. The gate had its own flags splitter and lost the same bytes, the changelog said otherwise, and `usage()` still wrote past the
  bound: all repaired. Figures in one Outcome were one test short.
- **Second attack, on the finished code**: no High, no token lost or made. One Medium, a filesystem with no FIFOs still ended the capture, repaired; three Lows below.
- **Codex and CI**: a line for another user's terminal could still wait for ever. The first repair, a timer, lost the caller's own alarm: a third attack found it, and a child
  writes there now; the attack's scripts are clean on it.
- **CI's repeat pass reddened two dtlto cells, one held for 30 s, and the tests were the fault**: four backends at once ran `ln -sfn`, which Ubuntu 26.04's coreutils
  does as unlink, then link. One failed (`Already exists`) and waited for the full stderr with its own message, the client waited for it as it must; in the other file
  a release row went to a new file in the gap. With that `ln`
  the old cell hung within a minute here; with one rename 224 runs of it ended in 1.4 s at most.
- **Joined with rounds 334 and 336**, attacked again: no High, the join broke nothing; one Low of the child's repaired, two below. CI named a guide row, an inventory and a text pin that no local run had chosen.
  `tools-native_trace.md` had the pool escapes read after the shards (`UX-3781`); it was read for review 72, which round 336 carries.
- **Older tests**: ten of some 12,600 pinned the old answers or the old signature; all ten now state the new ones.

## Breaker Lows

- low · `tools/jobserver/client/wrappers/_common.sh` · scale · slow · a value with 100 kB of escaped auth words takes bash 3.2 s, 0.04 s before · `X=\ --jobserver-auth=3,4 repeated`
- low · `tools/jobserver/client/wrappers/_common.sh` · identity · over-pool · hand-written flags that end in an odd backslash swallow the auth added behind them, on main too · `MAKEFLAGS=-k and one backslash`
- low · `tools/bst_native_build_tracer.py` · unrun-mode · message · a capture that saw no process says the refused pool on stderr only, its coverage block is null · `--jobserver 4, a build with nothing to do`
- low · `tools/bst_native_build_tracer.py` · capacity · stops · the pool starts and then bst cannot, so a build that plain would run does not, on main too · `RLIMIT_NPROC 5 to 8`
- low · `tools/jobserver_preflight.py` · capacity · stops · a plan that needs more files than the hard limit stops with one sentence and no build, on main too · `--plan, ulimit -Hn 100`
- low · `tools/jobserver/controller.py` · ordering · mixed-files · a controller tick that outlives its join writes the dropped ledger again, the report stays right · `a tick of 4 s as the pool is refused`
- low · `bga/correlate.py` · unrun-mode · message · `bga correlate` does not say that the pool was refused or that records were lost; `analyze` and `compare` do · `a report with jobserver_refused`
- low · `bga/schemas.py` · unrun-mode · ours · the items of `pinned_elements` are typed as objects and published as names, on main too · `analyze --format json under jsonschema`

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-3668 | design: no High; nine findings, five repaired, one filed | 210k | 55 | 22.6 m | $2.83 |
| verifier | sonnet-5-6 | high | UX-3661 | works; held on the gate's own splitter, a line past the bound and stale figures | 168k | 48 | 14.2 m | $1.18 |
| verifier | haiku-5-5 | high | UX-3666 | blind: four rows pass; the vault write-back's exit was not disclosed | 183k | 40 | 17.1 m | $0.08 |
| breaker | opus-5-6 | high | UX-3779 | second pass: no High; one Medium repaired, three Lows | 215k | 39 | 30.2 m | $2.24 |
| breaker | opus-5-6 | high | UX-3668 | third pass, on the repair for Codex: no High; three Mediums, the repair replaced | 66k | 14 | 11.3 m | $0.82 |
| breaker | opus-5-6 | high | UX-3779 | the head joined with rounds 334 and 336: no High; three Lows, one repaired | 144k | 32 | 6 m | $1.56 |
| session | opus-5-6 | - | UX-3666 | four rows closed, two filed | 1041k | 274 | 165.2 m | $21.34 |
