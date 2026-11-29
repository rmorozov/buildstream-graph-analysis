# Round 177 - `bga snapshot`'s tail at three times freedesktop-sdk

Run on 2026-11-29 from Ruslan's report that the tail takes 10+ minutes
after the build on a project three times freedesktop-sdk's size, with
both planes, the hook and the spine on. The measurements, the fixture
and the ranking are in
[`perf-snapshot-tail-2026-11-29.md`](perf-snapshot-tail-2026-11-29.md).

```text
closed   UX-1430 UX-1431
filed    UX-1432 UX-1433 UX-1434
```

Round 176 is the outsider-walk round (`UX-1391`'s Outcome, #354), so
this round takes 177. Its ids start at `UX-1430` to stay clear of #354.

## What closed

- `UX-1430`: the raw log gzips on a thread beside the Plane 2 report.
  At 1M processes, 20.6 s in series becomes 0.3-0.9 s of wait.
- `UX-1431`: the report reads binary names without 12.3M `basename`
  calls. 26.9 s becomes 23.7 s at 248,545 processes, with the report
  identical.

## Still open

- `UX-1432`: the report parses on one core, after the build. 74% of
  the tail, linear in processes, about 16 minutes near 10M.
- `UX-1433`: `list-contents` loads the project once per 200
  dependencies. Waits on the `calls` rows from Ruslan's `tail.json`.
- `UX-1434`: `copy_out` copies the raw log whole, in no timed phase.

## Agents

None. The session measured and wrote both rows itself.
