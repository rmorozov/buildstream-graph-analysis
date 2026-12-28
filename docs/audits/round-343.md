# Round 343 - the pilot kit on shared machines

Run on 2026-12-28 on `claude/project-thread-sa2dx9`, base main `acd1462e9`. Ruslan asked for the pilot batch of that day; this is its first lane. It is not known whether the pilot's
CI gives each job a container or lets jobs share a machine, so both are covered.

```text
closed        UX-4120 (High, filed here), UX-4021 (Medium); UX-4121 to UX-4139 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was found

- **The kit was written for a container per job.** On one machine two reviews that overlap got each other's comment, two that start in one second cost one its build, and a cancelled job left its build running.
- **A kept machine stayed on its first bga**: pip found the version there already and installed no newer commit of it. This was found while the row was worked.
- **`prune` could delete the only build that the next one of a class is judged by**, for it kept the last builds and not the last of each class.

## What changed

- **Each job of the kit has a folder, an install and a build name of its own**, and removes them. The build runs where the recording cannot begin, once, and its exit code is the step's.
- **A signal to the kit ends its build.** `bst` gets a Ctrl-C, for a SIGTERM leaves its cache daemon running.
- **`prune` keeps the last build of each class, kind and host** for 30 days, or `--older-than`'s; a size budget takes them last.

The real builds are [`data/round-343/shared_machine.sh`](data/round-343/shared_machine.sh); its output is in
[`UX-4120`](../backlog/scenarios/UX-4120-the-pilot-kit-mixes-up-jobs-that-share-a-machine.md).

This changes what the kit and `prune` do, so the merge waits for the owner's yes.

## Checks

- **60 mutations** over the two new test files, 58 red; the two green ones change nothing that a test can see, and are named in `UX-4120`.
- **The verifier** reproduced seven faults in the first version, all fixed: a foreign folder could name the program that `report` runs, a cancel of `timeout 3600 bst` took over 20 s, and `--max-store` deleted more than it had to.
- **Codex** on PR 589 found five: the order of two bundles of one second, a deleted name used again, a comparison that went on without its lock, a budget that took a last run which fitted, and a cleanup that let go of its lock too soon. All are fixed with a test.
- **Not read**: a network disk without locks, bash 4.4, and a CI service's own cancel; the signals were sent by hand.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-4120, UX-4021 | both rows closed, one of them filed here | 529k | 118 | 85.3 m | $10.12 |
| verifier | sonnet-5-6 | high | UX-4120, UX-4021 | 9 findings, 7 faults, all fixed | 255k | 25 | 23.7 m | $1.27 |
