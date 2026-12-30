# Round 359 - the trace reader on damaged logs

Run on 2026-12-30 on `claude/project-thread-k16nr9`, base main `9f097c90c`. The lane of a batch of four that is work on tests alone.

```text
closed        UX-3748 (Medium); UX-4443, UX-4444 and UX-4446 (filed here, Medium); UX-4445 (filed here, High)
filed, open   UX-4440, UX-4441 (Medium), UX-4442 (Low)
unused        UX-4447 to UX-4459
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was found

**The reader stands damage well.** A write cut at any byte costs that write and is counted, in every one of the logs generated, unless its cut meets one of the shapes of `UX-4441`. No damage made it invent a process or a path.

**One fault needs no damage** (`UX-4440`). A process that execs and is then killed, or still runs as the capture stops, is counted once for each program it ran. How often a finished build meets it is not known; it is fewer than 1 in 100 processes of a freedesktop-sdk build.

**Two are rare.** A cut just after a space in a command hides the next record and nothing says so. A number of 20 digits or more, which only corrupted bytes make, can end the whole report.

No reader was changed in this round.

## A red daily timing run, and a red main

Run 52746131182 on `fbc4fb65e` came after the lane was done. Both of its findings are faults of tests.

- **The report's memory budget read one doubling of Python's own table of names** (`UX-4443`). It explains the red of 2026-12-27 as well, whose cause `UX-3980` had left open.
- **The test of a hung cache server waited on its worker** (`UX-4444`): on a garbage collection of 31,513 tests' objects, or on another test's child.

Main's run on `f5dd8ecc4` was red twice after round 357:

- **The report made 746 calls a process on Python 3.11, one over its budget** (`UX-4445`). It asked an empty table for each process; it asks only where there is something in it now. The report is the same.
- **A test read a terminal before its last line had crossed it** (`UX-4446`).

## Checks

- **22 of 23 mutations red**; the last is seen by an older test ([`UX-3748`](../backlog/scenarios/UX-3748-the-native-log-reader-has-no-generated-input.md)).
- The two main properties held over 48,000 more damaged logs, from seed 359; the command and its output are in the task's Outcome.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-3748 | one row closed, three filed | 329k | 74 | 37.7 m | $6.44 |
| session | opus-5-6 | - | UX-4443, UX-4444, UX-4445, UX-4446 | four rows filed and closed | 136k | 69 | 43.2 m | $4.69 |
