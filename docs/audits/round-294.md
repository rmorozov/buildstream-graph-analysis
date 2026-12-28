# Round 294 - the directions page says what was decided

Run on 2026-12-24 on `claude/directions-rewrite-179809863928625`, base main `2a94aa009`. Ruslan found `docs/design/directions.md` overgrown and
hard to understand, and asked for a readable, short version.

```text
closed        UX-3340 (the page is rewritten; its old text is archived whole)
filed         none
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What changed

The page goes from 20,841 words to under 5,000. A map lists all 21 Directions, and each has the same short shape: the problem, the
decision, what was turned down. The old text is [directions-arguments.md](directions-arguments.md), word for word.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | unknown | UX-3340 | rewritten and archived | 250k | 28 | 8.6 m | $3.07 |
