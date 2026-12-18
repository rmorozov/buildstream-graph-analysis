# Round 196 - jobserver ledger reader follow-ups: UX-1643 and UX-1600 closed; UX-1730 filed

Run on 2026-12-04 on `claude/project-thread-roq38y`, base `main` 02686548. One lane of the steward's follow-up round;
the steward catches up and merges. The gate (`make push-check`) and the push are the session's; this document is
written before them.

```text
closed        UX-1643 UX-1600 (two rows)
filed         UX-1730 (one row)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## What closed

- `UX-1643`: the truncate case round 187 left open. Every writer of a landed `acquire` row appends one byte to
  `<ledger>.acquires`; the controller reads that count before its last tail read, and a count above the rows parsed,
  with no restart, is `erased`, `balanced: null`. A token taken with no row still reads `false`. The harness's
  `kept_out` is empty; the walk is 0 red of 1000.
- `UX-1600`: the shard parse keeps a raw-byte element in the jobserver maps per process, as the ledger and
  `read_pid_to_element` key it; every other Plane 2 consumer reads the `ignore` form as before.

## Filed

- `UX-1730`: walk seed 2356 sums the books one token past the pool, at `02686548` and here alike.

## Breaker

One cheap pass (sonnet, medium) on this lane's diff found 2, both fixed: a real `e.bst` beside `e\xff.bst` read as one
raw key in the maps (now keyed per pid), and a link planted at `<ledger>.acquires` read 4999 erased (now `lstat`). A
Python `acquire` row past `_LINE_MAX` would read erased; no Python writer writes one and `token.c` caps rows at 8192.

## Decisions

- `UX-1643`'s Required Fix (withhold on any unexplained shortfall) reddened 4 standing guards that hold a token taken
  with no row at `false` (`UX-1462`). The verdict is withheld only for an erasure the writers counted.
- `UX-1600`: the second decode, for the jobserver maps alone, over decoding all of Plane 2 with `surrogateescape`.

## For the steward

- `Harness.kept_out` is `frozenset()` here; lane A's `UX-1648` close edits the same line.
- `UX-1647` (open) asks the reused-pid schedule to raise `UX-1643`'s Violation; with `UX-1643` closed it cannot.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall |
|---|---|---|---|---|---|---|---|
| breaker pass 1 | sonnet | medium | `UX-1600`, `UX-1643` | 2 found, both fixed | 47k | 13 | 170 s |
