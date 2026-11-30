# Round 178 - the fold leaves the parent's one core

Run on 2026-11-30 on the integration branch `track/round-178` at
`670810d6`: UX-1436..1440 merged onto #355's head `46463db6`. The
measurements, the fixture and the recipe are in
[`perf-snapshot-tail-2026-11-29.md`](perf-snapshot-tail-2026-11-29.md),
its Round 178 section.

```text
closed   UX-1432 UX-1436 UX-1439 UX-1440
open     UX-1437 UX-1438
filed    none
```

Round 177 is PR #355, not merged. Its shaped rows (UX-1436..1440) are this
round's work, so this round takes 178.

## What closed

- `UX-1432`: the 2M `Plane 2 report` reads 72.6 / 75.4 s with the
  invocation log, against the 95 s bar (122.1 s in round 177). Identity
  is held by UX-1439's guard.
- `UX-1436`: the snapshot walks the merged records once, in the shards.
  At 2M it reads 72.6 / 75.4 s with the log and 63.0 s without, against
  105 s. Its sha bar moved by UX-1439's one re-baseline, which round 177's
  shaped rows record Ruslan allowing.
- `UX-1439`: the fold runs in sandbox shards, and the parent merges
  partials. At 2M it reads 72.6 / 75.4 s against 95 s, and parent VmHWM
  is 647 MB (1,551 MB at `46463db6`). Serial equals sharded.
- `UX-1440`: the jobserver readers come from the shards' own pairing.
  At 2M they read 0.0 s (136-144 s before), and the three answers equal
  base at all three sizes.

## Still open

- `UX-1437`: alone it measured 3.8 s against the 6 s bar. Once UX-1439
  moved the fold off the parent, its share can no longer be read apart.
  Stays 🟡 In Progress.
- `UX-1438`: its parts are measured on a 300x300 generated log, at 0.998
  coverage. Its Acceptance asks for the 248,545-process snapshot's six
  parts, at least 90% coverage, and `--list` totals unchanged. The combined
  reading does not measure those, so the row stays 🟡 In Progress until
  they are run.

## Measurements

The combined reading: `670810d6` against `46463db6`, four cores, each
step run alone on a quiet host, `step.py <store> <log> report`, with
`JOBSERVER=1` for the `--jobserver` columns.

```text
log (processes) | base report | new report | base --jobserver | new --jobserver | VmHWM base -> new
p250k (248,545) | 19.3 / 19.2 s | 11.2 / 10.4 s | 40.1 / 41.1 s | 10.8 / 10.4 s | 248 -> 201 MB
p1m (998,352)   | 72.9 / 74.1 s | 35.1 / 36.0 s | 164.4 / 157.0 s | 38.8 / 40.0 s | 796 -> 400 MB
p2m             | 149.3 / 153.6 s | 72.6 / 75.4 s | 300.8 / 300.9 s | 78.4 / 77.7 s | 1551 -> 647 MB
```

- Parent CPU at 2M: 105.7 s base, 6.1 s new. With `--jobserver`: 255.2 s
  base, 5.6 s new. Worker max RSS at 2M: 412 -> 527 MB (676 MB with
  `--jobserver`).
- Report sorted-key sha256, new tree: `457aa26224673c64` (248,545),
  `dd4a0b7e01ba8062` (1M), `3d130fe8824af3a0` (2M). These are UX-1439's
  re-baseline; base was `c99e90f0f33e9d9e`, `3bbe39b4ffa17533`,
  `eb7a8beef5ca2bd8`. The same with and without `--jobserver`.
- Jobserver answers, base and new identical: `d1446843a85bb652`,
  `33fac6d3f434fe7c`, `39b1c8d97f2ad629`.
- Without the invocation log, new tree, 2M, one run at load 0.22: 63.0 s,
  VmHWM 640 MB, parent CPU 4.4 s, sha `c180bc68ca77cb78`.

## Agents

| role | model | effort | task | outcome | cost |
|---|---|---|---|---|---|
| implementer | opus-5-5 | — | UX-1436 the merge plan in the pid shards | merged; HOLD (no-spine durations, one-core regression) fixed | $8.01 |
| implementer | sonnet-5-5 | — | UX-1437 one command parse per record | merged; HOLD (7 surviving mutations) fixed | $1.78 |
| implementer | sonnet-5-5 | — | UX-1438 tail.json names the report's parts | merged; HOLD (3 guard gaps) fixed | $1.11 |
| verifier | sonnet-5-5 | — | UX-1438 | HOLD, 3 guard gaps | $0.30 |
| verifier | sonnet-5-5 | — | UX-1437 | HOLD, 7 surviving mutations | $0.29 |
| verifier | sonnet-5-5 | — | UX-1436 | HOLD, durations hole and one-core regression | $0.78 |
| integrator | sonnet-5-5 | — | merge 1436-1438 onto track/round-178 | 190339bc, gates green | $0.30 |
| implementer | opus-5-5 | — | UX-1439 the fold in sandbox shards | merged; HOLD (dev_sizes, 7 merge mutants) fixed; 33/36 mutants red | $31.11 |
| implementer | sonnet-5-5 | — | UX-1440 the jobserver readers from the shards | merged; line-0 rank gap fixed | $2.80 |
| verifier | sonnet-5-5 | — | UX-1440 | PASS after rework | $0.69 |
| verifier | sonnet-5-5 | — | UX-1439 | HOLD: dev_sizes red, 7 merge mutants unpinned | $2.04 |
| integrator | opus-5-5 | high | merge 1439 then 1440 through FoldShards | 627dbcd3, 1ff8d048, 670810d6; identity held | $2.20 |
| closer | haiku-5-5 | — | round 178 close, fixing guide 7a | four closed, two held in progress | $0.51 |

Costs are the ledger's `dev_track_cost.py --ledger` cells. Their token
measure is fresh tokens, not the final-context figures in the round's
brief: the UX-1439 implementer reads 3458k fresh against 127k final
context, and the UX-1436 implementer 688k against 205k.

## Review

No review of this round is recorded yet.
