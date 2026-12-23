# Round 279 - CI jobs end by a limit of their own

Run on 2026-12-23 on `claude/project-thread-zp0fuj`, base main `18af04dee`: lane C of the robustness batch. Its question is what
stops a CI job that no longer moves.

```text
closed        UX-2759, UX-2757, UX-2756
filed         UX-3140 (Medium, open)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was found

No job stated a limit, so one stalled `apt-get` held a runner for two hours. A slow mirror is ordinary, though: one install on a
green pull request took over 13 minutes, so the install is tried three times instead of only cut (`UX-2759`).

The small tier takes any new test file by default. It had grown from 1036 s to past its 3600 s bound in three weeks, and 37 of its
860 files were 3687 s of its 4449 s on CI's record (`UX-2757`).

The weekly mutation run already ends at GitHub's six hours and publishes nothing (`UX-3140`).

## What went wrong

The first single-process run of the new tier was red on every Python for this document, which did not exist yet. The second was
green on all four, 545 to 719 s.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | unknown | UX-2759, UX-2757, UX-2756: time limits, the small tier, the browser sweep | 3 rows closed, 1 filed | 276k | 67 | 50.1 m | $4.72 |
