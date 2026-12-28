# Round 344 - the pilot kit on real freedesktop-sdk changes

Run on 2026-12-28 on `claude/project-thread-32nuje`, base main `acd1462e9`, then `78f1ffd4a`. Ruslan asked for the pilot batch of that day; this is its second lane. The builds are GitHub's free runners only.

```text
open          UX-4140 (High, filed here): the builds are not read yet
closed        UX-4141 (High, filed here); UX-4142 to UX-4159 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was found before a build

- **An enforcing pilot failed jobs on a rule that the band refuses to fall back on.** 11 stored captures, each judged after ten random orders of the others by
  [`data/round-344/replay.py`](data/round-344/replay.py): no verdict was the band's, for GitHub's runners show five CPU models, and 39 of 110 were red by the fixed 1% rule. 24 of those had no slowdown put in.

## What changed

- **`PILOT_ENFORCE=on` fails a job only where the band judged it** (`UX-4141`). This changes what the kit does, so the merge waits for the owner's yes.

## The rehearsal

The series, the steps and the four sentences said before any build are in
[`UX-4140`](../backlog/scenarios/UX-4140-the-pilot-kit-has-not-run-on-a-real-projects-changes.md). The first run stopped before a build: freedesktop-sdk's `cargo2` source needs `tomlkit`, which the runner had not installed.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-4140, UX-4141 | one row closed, the rehearsal designed and started | 595k | 124 | 184.5 m | $9.51 |
