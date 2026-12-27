# Round 337 - the store at several hundred builds a day

Run on 2026-12-26 on `claude/project-thread-4o7kjt`, base main `13addcc87`. Ruslan chose this lane from the evening batch: read the store at the daily load, then design, not build, what a
release is in it.

```text
closed        UX-3743, UX-3746, UX-4007
filed         UX-4000 (High), UX-4001 to UX-4005 (Medium), UX-4006 (Low), UX-4008, UX-4009 (Medium); UX-4010 to UX-4019 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was read

- **The store holds up**: 3,000 real-sized captures list in 3.2 s, compare in 7 s and prune in under a second, all under 125 MB of memory.
- **Its disk does not**: 39 MB a capture, 11.6 GB for a day of 300, four fifths of it the raw log.
- **The gate can be wrong**: `--band-from-class` counts builds that failed. With five of the last ten red, a build 40% slower reads "no significant change" (`UX-4000`).
- **A gate that reads bundles unpacks them all**: 0.92 s for each whole bundle, so minutes at a day of builds (`UX-4001`).
- **Two captures that end together answer right**, on real BuildStream builds. `prune` beside a capture does not (`UX-4003`).

The table and its commands are in [`UX-3743`](../backlog/scenarios/UX-3743-the-store-is-not-read-at-hundreds-of-builds-a-day.md), the scripts in [`data/round-337`](data/round-337), the design in
[`release-cost.md`](../design/release-cost.md).

## What the owner chose, 2026-12-27

- **A release is a name the pipeline declares**, the build number without its last part. His numbers showed that ordering releases by date was wrong, and the design was corrected.
- **A capture keeps that name now** (`UX-4007`), so the nights taken from here on can be compared by release when the command exists (`UX-4008`).

## Checks

- **The readings changed no code**, and `UX-4007` did: nine mutations red, three real captures. The scripts were run again after their last edit, and gave the figures quoted; the raw log in the fixture is a real head repeated, so nothing here reads a timeline.
- **Codex** on PR 577: one P1, the real captures were told and not reproducible. They are a script now, with its output in `UX-4007`.
- **Not read**: a store on a network disk, two hosts writing one store, 3,000 whole bundles.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-3743 | one reading closed, one design written, seven rows filed | 326k | 70 | 20.9 m | $5.56 |
