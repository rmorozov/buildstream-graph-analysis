# Round 383 - the 0.12.0 release: a newcomer's test, a review, and a wording

Run on 2027-01-01 on `claude/project-thread-3nbrow`, base main `3292fb3d4`. The owner asked for the two readings that a release needs, and for one wording fix with them.

```text
closed        UX-4493 (Low, open since round 362), UX-4682 (filed here, High), UX-4683 (filed here, Medium),
              UX-4680 (0.12.0 extending, 2275 → 2380)
filed, open   UX-4684, UX-4685 and UX-4686 (Medium), UX-4681 (Low); UX-4687 to UX-4699 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The walk

Seed 15 on `3292fb3d4`, in [`walk-seed-15.md`](walk-seed-15.md): 18 real builds, one stopped and two failed among them. Every figure of the new pages that has a command beside it was that command's.
The two wrong statements were both of builds that did not finish, which the real captures at hand hardly have:

- **The time of the path was called idle** ([`UX-4682`](../backlog/scenarios/UX-4682-the-path-of-a-build-that-did-not-reach-its-target-is-called-idle.md)). The walk back starts at the target, and a target that never ran is connected to nothing. It is like asking the last runner of a relay how the race went, when the baton never reached them.
- **A stopped element was called cached** ([`UX-4683`](../backlog/scenarios/UX-4683-an-element-that-a-stop-cut-short-is-counted-as-cached.md)): BuildStream counts both as skipped.

## The review

Review 79: the documents still described the page that round 379 replaced. 22 sentences are put right and four added; one function without a caller is filed (`UX-4681`).

## The wording

`bga analyze` and `bga correlate` say "saves up to" (`UX-4493`), as the page does.

## The outside review

One finding, true: the scheduled count of a stopped build that was extracted before held the stopped elements twice. Fixed on top of the cut (`UX-4683`).

## The release

The Unreleased section stands under "In detail"; the head is new. `TestEveryVersionedReleaseIsTagged` is red until the tag `v0.12.0`, which is the owner's. It goes on the branch's last commit.

## Checks

- **19 of 19 mutations red**, in the tasks' Outcomes.
- 45 captures of real projects keep their attribution; 4,000 elements take the same time as on main.
- **Not shown:** the Perfetto handoff, as the walk had no network.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| walker | sonnet-5-6 | medium | UX-4680 | walk seed 15, driving half: report, 13 findings | 220k | 74 | 22.5 m | $1.94 |
| researcher | sonnet-5-6 | low | UX-4680 | architecture review 79, reading half: 26 findings, all fixed | 167k | 46 | 4.4 m | $0.89 |
| session | opus-5-6 | - | UX-4493, UX-4682, UX-4683 | the wording fix, the review and the walk judged, two rows from the walk fixed | 485k | 95 | 36.9 m | $8.28 |
