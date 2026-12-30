# Round 359 - the trace reader on damaged logs

Run on 2026-12-30 on `claude/project-thread-k16nr9`, base main `9f097c90c`. The lane of a batch of four that is work on tests alone.

```text
closed        UX-3748 (Medium)
filed, open   UX-4440, UX-4441 (Medium), UX-4442 (Low)
unused        UX-4443 to UX-4459
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was found

**The reader stands damage well.** A write cut at any byte costs that write and is counted, in every one of the logs generated, unless its cut meets one of the shapes of `UX-4441`. No damage made it invent a process or a path.

**One fault needs no damage** (`UX-4440`). A process that execs and is then killed, or still runs as the capture stops, is counted once for each program it ran. How often a finished build meets it is not known; it is fewer than 1 in 100 processes of a freedesktop-sdk build.

**Two are rare.** A cut just after a space in a command hides the next record and nothing says so. A number of 20 digits or more, which only corrupted bytes make, can end the whole report.

No reader was changed in this round.

## Checks

- **22 of 23 mutations red**; the last is seen by an older test ([`UX-3748`](../backlog/scenarios/UX-3748-the-native-log-reader-has-no-generated-input.md)).
- The two main properties held over 48,000 more damaged logs, from seed 359; the command and its output are in the task's Outcome.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-3748 | one row closed, three filed | 329k | 74 | 37.7 m | $6.44 |
