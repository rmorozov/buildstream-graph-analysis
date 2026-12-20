# Round 236 - lane T, "trust the lab": the reference bounds applied, C3 on make, the repeat-signal kill

Run on 2026-12-20 on `claude/project-thread-p12u1k`, base main `5e09bdf53`. Lane T of the 2026-12-20 backlog
overview. No closer ran: rows moved by the session with `dev_close_task.py --move --note-file`.

```text
closed        UX-2333 (`--reference R` sets the bounds), UX-2335 (C3 reads the vault on a make-only pool),
              UX-2336 (a repeat unwind signal killed the lab at interpreter exit; adopted from draft #438),
              UX-2450 (one preempted tick unjudged C2 and C4 at N 4)
open          UX-2289 (the sampler half fixed; the harness's legitimate refusals on a busy host still red cells)
filed         UX-2450
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## The re-sweep

Six families (seed 1) x N 4, 13, 32 x off, auto, patched, `--reference 3`: 54 normal runs and 36 reference runs,
33 min on this 4-core container, real bst 2.8.2:

```text
round 230 (provisional bounds)   passed 21 · unjudged 11 · refused 22 · failed 0
round 236 (--reference 3)        passed 46 · unjudged 0  · refused 8  · failed 0
refused: start_lag 4 · lateness p99 2 · lateness max 2 · done-to-EOF 1 · sensor_drift 1
C3 on pool arms: pass 30 (20 on the vault plane) · unjudged 6, all harness-refused
```

The first family's run showed an N 4 drift reference too strict for N 13 and 32 (bound 0.988, four of four pool
runs refused at 0.896-0.966); the pool reference moved to the largest N, its miss floored at one compared row. No
checker failed: the lab still has not found a product defect in a finished build.

## df15114ab's 3.11 red

It was `TestAControllerMoveInsideAQueuedBurst`'s float sum on Python < 3.12, already fixed on main by 7bbe28a79;
not UX-2289's family.

## The gates

- **No breaker**: `dev_breaker_due.py --base origin/main` reads `not due` (the lab is not systems code by its list).
- **Verifier**: one sonnet verifier over the five commits; its verdicts are in the session's row.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-5 | unknown | lane T, round 236 | round 236 closed; UX-2289 open | 700k | 300 | 240 m | $14.00 |
| verifier | sonnet-5-5 | unknown | verify UX-2333/2335/2336/2450, UX-2289 progress | see the session's reply | — | — | — | — |

This document's commit ran with `BGA_SKIP_SELECTOR=1`: its dateline guard reads the first commit, which an
uncommitted document cannot have.
