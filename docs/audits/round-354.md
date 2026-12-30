# Round 354 - the 0.11.0 release: a gate for reviews, and one build that could switch it off

Run on 2026-12-30 on `claude/project-thread-5dykd3`, base main `9f097c90c`. The last lane of the batch of five that the owner chose the evening before.

```text
closed        UX-4341 (filed here, High), UX-4340 (0.11.0 extending, 2251 → 2275)
filed, open   UX-4342 and UX-4344 (Medium), UX-4343 (Low); UX-4345 to UX-4359 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The walk

Seed 14 on `9f097c90c`, in [`walk-seed-14.md`](walk-seed-14.md): about 60 real builds of 5 to 30 s. Round 352 had judged builds of minutes to hours, and builds of seconds are where its rules had not been.

## The gate that one build switched off

The gates on a pair of builds stop where either is measured too coarsely. The element gate came later and does not read the pair: it goes by the builds of the class. It stopped with the others,
so after one build of 4.7 s a review at 1.84 times its CPU time passed, under a headline that said REGRESSED
([`UX-4341`](../backlog/scenarios/UX-4341-a-coarse-baseline-turns-the-element-gate-off.md)). It is like a race judge who sends everybody home because one runner's shoes are untied.

## The review

Review 75: the new gate had reached the pages of the comment and of the pilot, and not those that list the gates. Eleven sentences are put right, nothing filed.

## The release

The Unreleased section stands under "In detail"; the head is new. `TestEveryVersionedReleaseIsTagged` is red until the tag `v0.11.0`, which is the owner's. It goes on the branch's last commit.

## Checks

- **8 mutations red** (`UX-4341`).
- The 97 judged builds of three real series keep their verdicts, and so does each build of the walk's store but the one pair.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| walker | sonnet-5-6 | medium | UX-4340 | walk seed 14, driving half: report, four filings | 183k | 57 | 22.0 m | $1.47 |
| researcher | sonnet-5-6 | low | UX-4340 | architecture review 75, reading half: eleven findings, all but one fixed | 139k | 20 | 1.4 m | $0.53 |
| session | opus-5-6 | - | UX-4340, UX-4341 | the element gate repaired; the walk judged; the 0.11.0 cut | 285k | 50 | 28.8 m | $4.54 |
