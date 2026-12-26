# Round 323 - one report, one direction for builders

Run on 2026-12-26 on `claude/project-thread-sn1s07`, base main `415f9cee5`. Ruslan asked to fix the bug that the CLI role audit had found.

```text
closed        UX-3725 (one report said to lower `--builders` and to raise build concurrency), UX-3726 (a lab test judged a run that the harness refused)
filed         UX-3725, UX-3726, both closed here; UX-3727 (the lab's meter is stuck in the kernel), open; UX-3728, UX-3729 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

The line about idle capacity with work ready was written in `UX-48`, before the report had a builders recommendation, and read only its own bucket.
It now takes its advice from the recommendations printed above it, and claims nothing where there are none. No figure and no JSON key moved.

## The red CI

Suite (2) of the pull request was red twice in the lab's test file, on tests that this change does not touch. The second red was the test's own fault and is
`UX-3726`. The first is not solved: its cause is not known, and `UX-3727` asks for the record that would name it.

`new-tests (1)`, which repeats the file beside load, was then red once in the same file: a stalled run's 1.5 s ran out before its build began. That test and
four others in the file with a fixed time now wait for the event instead; `UX-3726` lists each delay that was forced.

## Checks

- **Mutations**: eight, all red ([`UX-3725`](../backlog/scenarios/UX-3725-one-report-says-lower-builders-and-raise-them.md)).
- **Verifier and breaker**: neither ran; rows by the session, no systems code; the merge steward read the change and asked for the memory case and the page's label.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | unknown | UX-3725 | one direction for builders in the report | 195k | 34 | 3.6 m | $2.54 |
