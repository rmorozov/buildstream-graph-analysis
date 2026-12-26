# Round 245 - UX-2211 designed: one token pool for unpatched runs, and the reading that argues for retiring it

Run on 2026-12-22 on `claude/project-thread-uan5xj`, base main `400aa292e`. Ruslan chose this row as design only, on the
project card (09:34Z): the build waits until lane T (round 241) lands, since both edit signals in the same tracer. No
product code changed; the one tool edit is `PRICES`, the same two cards as round 246's.

```text
closed        none (UX-2211 stays open, with its Decision and one pass under `## Attacks`)
filed         UX-2610 (the patched memory gate counts each build twice: 17 jobs where 8 run)
updated       UX-2355 (a cause that fits its hang, reproduced 12 of 18 on main; now depends on UX-2211)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

30 real builds, 5 arms, two examples, 3 repeats, on this 4 vCPU container. Median wall, `21-grant-order` and
`13-mixed-graph`: off 37.7 / 49.6 s, auto 50.7 / 50.9, patched 49.1 / 52.1, the one-pool prototype 50.0 / 61.3, main's
`BGA_ADMISSION=1` 67.4 / 112.5. The one pool ends the hang and most of the loss, and beats neither auto nor the patch.

## The gates

- **Design**: one breaker pass on version 1: 1 new High (the refund of a lost token could mint one) and 7 Mediums.
  Version 2's refund was prototyped and the breaker's own drivers repeated: no refund on a healthy walk, one on a real loss.
- **Not run**: version 2's answers on a waiter outliving its build, the withdraw ticket, the seed floor and the readers.
  No pass has read version 2; one is owed if the owner chooses to build it.
- **Open with the owner**: build it, or retire unpatched admission and keep the bst patch as the one pool.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-2211 | design pass: 1 new High, 7 Mediums, 6 Lows | 172k | 30 | 14.8 m | $2.09 |
| session | opus-5-6 | unknown | UX-2211 | reproduced the hang, prototyped, measured, designed v1-v2 | 466k | 81 | 60.1 m | $7.04 |

This document's commit ran with `BGA_SKIP_SELECTOR=1`: its dateline guard reads the first commit, which an uncommitted
document cannot have.

## Breaker Lows

All six are in the design or its prototype, none on main.

- low · `tools/native_trace/bwrap_shim.py` · unrun-mode · over-pool · an inherited `BGA_ADMITTED=1` turns admission off · `env BGA_ADMITTED=1`
- low · `tools/native_trace/bwrap_shim.py` · unrun-mode · slow · a version query waits for a token · `bwrap --version`
- low · `tools/jobserver/controller.py` · identity · over-pool · a helper replaced mid-capture hides running admits · `mv new bga-token`
- low · `tools/jobserver/controller.py` · signal · slow · one stopped waiter vetoes the refund · `kill -STOP`
- low · `tools/jobserver/client/token.c` · signal · over-pool · on TERM the token is home before the sandbox has gone · `kill -TERM`
- low · `tools/bst_native_build_tracer.py` · capacity · slow · the prototype's seed is below the Decision's formula · `share 0.5, width 8`
