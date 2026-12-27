# Round 340 - the capture store, safe beside running captures

Run on 2026-12-27 on `claude/project-thread-i5u9hv`, base main `0d14e8ad7`. Ruslan chose the batch; this lane took the store's rows that round 337 filed.
UX-4001 and UX-4005 change the code of round 338, so they came after it, in a second pull request.

```text
closed        UX-4003, UX-4002, UX-4006, UX-4005, UX-4001
filed         none; UX-4060 to UX-4079 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What a user sees

- **`prune` no longer deletes a capture whose `bga snapshot` still works on it**, nor the run it will be compared with, from another container either. Before, the
  command exited 0 with nothing kept.
- **`prune --older-than` goes by when a build ran.** A copied or restored store loses its old captures at the next prune; it kept them all before.
- **`--list` says that a capture is in progress**, where it said that its build produced nothing.
- **A build that overlaps an older one is compared with that one** if it has ended by then.
- **A large store answers sooner.** At 3,000 runs, ten days of the owner's builds, a comparison takes 1.5 s for 4.8 s and the page 2.4 s for 6.1 s. The page and the trend
  judge a run by the last 100 that count, where they took all.
- **A review's gate over kept bundles opens only those it judges by**: over 40 whole ones 1.7 s and 28 MB of scratch, for 6.0 s and 1,365 MB. A damaged bundle that it does not
  reach no longer refuses it.

## Checks

- **Real builds**: five cells on BuildStream 2.8.2, main beside this tree, in `UX-4003`. All five lose a run on main; here none of the four that `prune` could cause does.
- **The verifier held the first version**, on overlapping builds and on a killed container's marker. Both were repaired and the overlap is a real-build cell now.
- **A second verifier** broke the first version of UX-4001 and UX-4005 seven ways, among them a damaged bundle that the gate answered from. All are repaired with a guard each.
- **Codex** on PR 584: one P2, fully cached runs hid measured builds from an element's history; repaired, with its guard.
- **Codex** on PR 579: one P2, `--max-store` beside another rule did not count a kept baseline; repaired, with its guard.
- **Joined with round 338** (`counted.py`): with both merged as they were, `prune` kept the newest healthy run and the comparison wanted the newest of its own class, host and
  kind, so a review build could still lose its run to a night after it. Repaired in the join, with a check over random stores.
- **Mutations**: 79 red, in the five task files and the signal guard.
- **Before and after on one host**: every answer over the two trees of bundles is the same; over 300 runs one field differs, an age that was called exact and was not.
- **Not read**: a store on a network disk written from several hosts, which the row leaves out.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| verifier | sonnet-5-6 | high | UX-4003 | held: overlapping builds lost their baseline, a killed container's marker never died, five mutations lived; all repaired | 112k | 35 | 19 m | $0.90 |
| session | opus-5-6 | - | UX-4003,UX-4002,UX-4006 | three rows closed | 292k | 59 | 42.7 m | $5.13 |
| verifier | sonnet-5-6 | high | UX-4001,UX-4005 | held: seven faults, among them a damaged bundle answered from; all repaired | 145k | 37 | 13.6 m | $1.13 |
| session | opus-5-6 | - | UX-4001,UX-4005 | two rows closed, and the join with round 338 | 526k | 161 | 111 m | $11.58 |
