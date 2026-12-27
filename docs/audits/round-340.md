# Round 340 - the capture store, safe beside running captures

Run on 2026-12-27 on `claude/project-thread-i5u9hv`, base main `0d14e8ad7`. Ruslan chose the batch; this lane took the store's rows that round 337 filed.
UX-4001 and UX-4005 change the code of round 338 and follow it in a second pull request.

```text
closed        UX-4003, UX-4002, UX-4006
filed         none; UX-4060 to UX-4079 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What a user sees

- **`prune` no longer deletes a capture whose `bga snapshot` still works on it**, nor the run it will be compared with, from another container either. Before, the
  command exited 0 with nothing kept.
- **`prune --older-than` goes by when a build ran.** A copied or restored store loses its old captures at the next prune; it kept them all before.
- **`--list` says that a capture is in progress**, where it said that its build produced nothing.
- **A build that overlaps an older one is compared with that one** if it has ended by then.

## Checks

- **Real builds**: five cells on BuildStream 2.8.2, main beside this tree, in `UX-4003`. All five lose a run on main; here none of the four that `prune` could cause does.
- **The verifier held the first version**, on overlapping builds and on a killed container's marker. Both were repaired and the overlap is a real-build cell now.
- **Codex** on PR 579: one P2, `--max-store` beside another rule did not count a kept baseline; repaired, with its guard.
- **Joined with round 338** (`counted.py`): with both merged as they were, `prune` kept the newest healthy run and the comparison wanted the newest of its own class, host and
  kind, so a review build could still lose its run to a night after it. Repaired in the join, with a check over random stores.
- **Mutations**: 42 red, in the three task files and the signal guard.
- **Not read**: a store on a network disk written from several hosts, which the row leaves out.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| verifier | sonnet-5-6 | high | UX-4003 | held: overlapping builds lost their baseline, a killed container's marker never died, five mutations lived; all repaired | 112k | 35 | 19 m | $0.90 |
| session | opus-5-6 | - | UX-4003,UX-4002,UX-4006 | three rows closed | 292k | 59 | 42.7 m | $5.13 |
