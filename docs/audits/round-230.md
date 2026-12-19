# Round 230 - lane L: the scenario lab on real bst, its positive control and its first sweep

Run on 2026-12-19 on `claude/project-thread-xur055`, caught up onto main `df15114ab`. Lane L of the 2026-12-19
backlog overview. No closer ran: rows moved by the session with `dev_close_task.py --move --note-file`.

```text
closed        UX-2313 (a meter with no closing row settled its runs as passed), UX-2312 (folded as never reached
              the topology), UX-2330 (pinned ninja), UX-2331 (no coreutils in the sandbox), UX-2332 (lab --kill),
              UX-2334 (generated make recipes never joined the pool)
open          UX-2286 (smoke step landed; needs a runner mutation and UX-2333), UX-2333, UX-2335, UX-2289
filed         UX-2330..2335; UX-2236 Medium -> High, UX-2333 Medium -> High
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## The positive control

`tools.vcpu.lab topo-8baf86f4d8d2 --arms patched --cores 13,32 --seeds 1,2 --kill 4,8,14`: every kill that landed
mid-build read `balanced:false` with the whole pool gone, 8 of 8 (N 13 vault 0 of 12; N 32 vault 0-1 of 30-31).
That is UX-2236, larger than CI's one token: plain make takes tokens off the fifo without a ledger row. Before
UX-2334 the same kills read balanced, because no make was in the pool at all.

## The sweep

Six families (seed 1) x N 4, 13, 32 x off, auto, patched, 54 runs, 20 min on this 4-core container:

```text
passed 21 · unjudged 11 (C3 only, UX-2335) · refused 22 · failed 0
refused: lateness 12 (9 at N 4) · sensor_drift 9 (0.933-0.949 against 0.95) · host not quiet 1
```

No product defect in finished builds; the harness bounds decide which runs are judged (UX-2333).

## Agents

The session alone; its row in `docs/audits/agent-runs.md` (`UX-1908`) is an estimate.

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-5 | unknown | lane L | round closed; UX-2286, 2333, 2335 open | 900k | 400 | 300 m | $18.00 |

This document's commit ran with `BGA_SKIP_SELECTOR=1`: its dateline guard reads the first commit, which an
uncommitted document cannot have.
