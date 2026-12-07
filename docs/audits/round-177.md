# Round 177 - `bga snapshot`'s tail at three times freedesktop-sdk

Run on 2026-11-29 from Ruslan's report that the tail takes 10+ minutes
after the build on a project three times freedesktop-sdk's size, with
both planes, the hook and the spine on. The measurements, the fixture
and the ranking are in
[`perf-snapshot-tail-2026-11-29.md`](perf-snapshot-tail-2026-11-29.md).

```text
closed   UX-1430 UX-1431 UX-1433 UX-1434 UX-1435
filed    UX-1432 UX-1433 UX-1434 UX-1435
```

Round 176 is the outsider-walk round (`UX-1391`'s Outcome, #354), so
this round takes 177. Its ids start at `UX-1430` to stay clear of #354.

## What closed

- `UX-1430`: the raw log gzips on a thread beside the Plane 2 report.
  At 1M processes, 20.6 s in series becomes 0.3-0.9 s of wait.
- `UX-1431`: the report reads binary names without 12.3M `basename`
  calls. 26.9 s becomes 23.7 s at 248,545 processes, with the report
  identical.

- `UX-1433`: `list-contents` streams, bounded by argv, and halves a
  failed group. 17 calls become 1; 201 after one bad name, at most 17.
- `UX-1434`: the raw log is written out of the scratch into the
  destination's inode, opened sandbox-safe, in a timed phase.
- `UX-1435`: the 390px Back guard reads its place once the page has
  settled; it had redded `make push-check` four runs in four.

## Still open

- `UX-1432`: the records parse in pid shards, in worker processes. At
  2M processes on four cores, 190.2 s becomes 122.1 s, report identical,
  against the row's 95 s bar. The fold is the floor: 64% of the parent
  at 248,545 processes. Ruslan chose the across-cores shape on the card.

## Review

Ruslan's first review of #355 held eight findings, all answered on the
branch with a guard each: the gzip thread publishes only a whole copy
and shares the partial with its cancel (`UX-1430`); workers start by the
installed module name, the pool reads usable CPUs, and the packed store
is freed before the opens (`UX-1432`); dense `list-contents` failures go
one call per element (`UX-1433`); an existing `--raw-log` keeps its mode
(`UX-1434`); and `UX-1432` is open again on its time bar.

## Agents

| role | model | effort | task | outcome | cost |
|---|---|---|---|---|---|
| triager | haiku-5-5 | medium | PR #355 CI reds on 8d397fa3 | 3 real reds, all this round's bookkeeping | — |
| triager | haiku-5-5 | medium | PR #355 CI red on c2b42adc | 1 real red, UX-1434's phase off the tail vocabulary | — |
| triager | haiku-5-5 | medium | push-check red on 97378d8b | a flake in the 390px Back guard, not the diff (UX-1435) | — |
| architect | opus-5-5 | high | further tail wins after UX-1432 | five ranked rows; the fixture skips a `merged()` walk | — |

The session measured and wrote all six rows itself.
