# Round 341 - the last capture faults

Run on 2026-12-27 on `claude/project-thread-t39fvf`, base main `0d14e8ad7`. Ruslan chose the batch; this lane took what still stopped, held or misread a capture before the first real project.
Three of the four rows change behaviour, so the merge is Ruslan's.

```text
closed        UX-3943, 3960, 3961, 4009
filed         UX-4080; UX-4081 to UX-4099 unused
lows ended    7687526, 43a6aa4, 24258f3, 6815f0e, by UX-3961
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What a user sees

- **An element whose tool ran beside the pool reads "outside the pool"**, where it read `drew`; `null` (`-`) where the slots cannot say. Older captures read as before, and `bga compare` never read the verdict.
- **`--jobserver` near a limit of processes or files builds without the pool** and says so; `bst` could not start, or lost a job, on a host where the plain capture builds.
- A line of a wrapper, or of the library inside make, holds a build for 1 s at most while stderr has no room, then is dropped. It held it for as long as nobody read.
- A capture of a build that ran nothing says so in its coverage; a capture refused on `/dev/stdout` names a file that both write; a Ctrl-C in the report prints no worker's traceback.
- A capture with an element whose CPU time was not measured can be exported anonymized.

## Checks

- **Real captures**: run 52081362811, its slots counted again from its ledger: `components/ninja.bst` alone changes, 12 `drew` and 10 `offered, not drawn` stay. Run 51992599427, from before clients were counted, does not change.
- **Three attacks**, the third on the answer to Codex (below): no High. Three Mediums, all in the new line of the wrappers and the gate (a writer left behind at a process limit, a fork refused in a tool that had none, make's handler run in the gate's child): repaired, and
  the attack's scripts read clean. The second pass found Lows only.
- **Two verifiers**: the element built alone still read `drew`; a killed tool read `drew` where the documents said `null`; the report's workers outlived a TERM. All repaired. One guard read only its fixture: rewritten.
- **CI**: `test_a_terminal_with_room_that_costs_a_nap_a_line_costs_a_second_in_all` (UX-3668), unchanged but in a file this round edits, failed once in five runs under load: a parent that first looked at its child after the child
  had ended took no nap for the first line. The test's `waitpid` now finds it running at the first look. A parent made 20 ms late reds the old test and passes the new; a second line that skips the check of the second reds it.
- **Mutations**: 24 in the four task files, each red.

## Breaker Lows

- low · `tools/jobserver/client/wrappers/_common.sh` · capacity · message · with no `/proc` a line waits 0.3 to 0.7 s, not a second · `a slow reader and no /proc/uptime`
- low · `tools/jobserver/client/wrappers/_common.sh` · scale · slow · each wrapper whose line waits turns on the clock for its second · `many wrappers on one full stderr`
- low · `tools/jobserver/client/wrappers/_common.sh` · capacity · stops · a process limit reached between two of a wrapper's steps ends it at its line, bash after 15 s · `RLIMIT_NPROC 1 at bga_say`
- low · `tools/jobserver/client/wrappers/_common.sh` · ordering · interrupt · of TERM and then INT within the second the exit names INT · `both to the group, 0.1 s apart`
- low · `tools/jobserver/client/jsgate.c` · unrun-mode · slow · a wrapper's line and then its make's take 2 s · `BST_TRACE_JOBSERVER_SUBPOOL=nonsense and a relay that fails`
- low · `tools/jobserver/client/wrappers/_common.sh` · signal · ours · KILL, or QUIT in dash, leaves two processes for the rest of the second · `kill -KILL of the wrapper alone`
- low · `tools/bst_native_build_tracer.py` · signal · interrupt · with a second thread a handler that raises can leave three signals blocked; a capture has none there · `SIGINT in _signals_blocked, 113 of 13570`
- low · `bga/viewer/views.js` · unrun-mode · message · a capture that lost its records and saw no process reads "Plane 2 not captured" in the page's status line, on main too · `lost_records and process_count 0`

## Codex

PR 581 at `0a9a46097`: one finding, on UX-3943: a second at the ceiling does not cover what the pool's ticks may miss. True; repaired with the ticks' own distance and error, and written in the task file.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-3943, UX-3960, UX-3961 | three passes: no High; four Mediums and two Lows repaired, eight Lows written down, one row filed | 472k | 60 | 39.5 m | $4.72 |
| verifier | sonnet-5-6 | high | UX-3943, UX-3960, UX-3961, UX-4009 | held on the element built alone, a killed tool's verdict and workers that outlive a TERM; all repaired | 293k | 47 | 30.6 m | $1.70 |
| verifier | haiku-5-5 | high | UX-3943, UX-4009 | blind: figures hold; one guard read only its fixture, rewritten | 80k | 27 | 4.4 m | $0.04 |
| session | opus-5-6 | - | UX-3943, UX-3960, UX-3961, UX-4009 | four Mediums closed, four Lows ended | 631k | 143 | 68 m | $12.10 |
