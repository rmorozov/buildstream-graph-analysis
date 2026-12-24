# Round 300 - what can be done here

Run on 2026-12-24 on `claude/project-thread-1nrkpn`, base main `5c050cb6e`, joined with `1f34b7ef1`. The second batch of the
proposal that round 289 began: `bga doctor` says what a reader can do on this machine and with the capture beside them,
`bga blast --no-cost` answers where BuildStream is not installed, and the demo store answers every reader.

```text
closed        UX-3450 (`bga doctor` says what can be done here), UX-3451 (`bga blast --no-cost` from the .bst files),
              UX-3452 (the demo store holds the Plane 2 report)
filed         none beyond these three
left          nothing of the proposal; what is behind a junction is not read by the new `blast` answer, and it says so
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What a reader sees

`bga doctor` prints three answers above its checks, and `can` in its JSON holds the same; its checks and exit code are as they
were. `bga blast ELEMENT --no-cost` with no snapshot and no `bst` printed an error and now prints an answer marked as an upper
bound (`read_from: files`); with `bst`, or with a snapshot, the answers are as they were. `bga correlate` works in the demo store.

## Checks

The first verification held all three rows with 22 findings, and the `blast` answer was rewritten as a module of its own.
The second held two rows with nine: a junction that `project.conf` itself reads, default targets written as patterns, and a
capture taken on a warm cache were the ones a real project would meet. All are fixed but one: a report remade from the raw
log lacks what only the capture knew, and the guide says so. 50 mutations redden the new guards. On 24 random projects, 567
edits against BuildStream 2.8.2's own keys, no moved key was missing from an answer that claimed to hold
(`docs/audits/data/round-300/blast_against_keys.py`; the command and a sample are in UX-3451's Outcome).

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| verifier | sonnet-5-6 | high | UX-3450..UX-3452 | HOLD on 3 rows, 22 findings, all fixed | 417k | 76 | 24.7 m | $2.68 |
| verifier | sonnet-5-6 | high | UX-3450, UX-3451 | HOLD on 2 rows, 9 findings: 8 fixed, 1 documented | 138k | 45 | 9.7 m | $1.20 |
| session | opus-5-6 | unknown | UX-3450..UX-3452 | built the batch, rewrote the `blast` answer once | 846k | 341 | 73 m | $20.42 |
