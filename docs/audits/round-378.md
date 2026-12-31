# Round 378 - lab tests survive a stalled disk

Run on 2026-12-31 on `claude/project-thread-6rvlb8`, on top of round 376 and in its pull request, whose suite was red on this twice.

```text
closed        UX-4642 (filed here, Medium), UX-3727 (Medium, open since round 323)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was found

Three of the lab's tests started nothing on CI in one day. The helper that keeps the lab's clock writes small files ten times a second in the loop that answers
requests, so it answers nothing while the disk is stalled. A disk that stops for 8 s at a time gives the same reds here, and with the files in memory both test
files pass. `UX-3727` had asked for this cause since round 323; a refused run now names what the kernel holds the helper on.

## Checks

- **4 of 4 mutations red**, in the task's Outcome.
- **Both lab test files pass on the stalled disk**, 148 tests on four workers.
- **Not shown:** why the run with the 300 orphans was refused on CI. Its log does not say; the reproduction gives the same failure.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-4642 | one row filed and closed, one older closed | 118k | 39 | 19.5 m | $2.93 |
