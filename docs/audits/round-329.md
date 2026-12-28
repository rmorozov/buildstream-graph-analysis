# Round 329 - what a comparison did not measure

Run on 2026-12-26 on `claude/project-thread-rz4fxi`, base `e41c358d4` (round 325, not on main yet). Ruslan chose to fix the wrong answers in `bga compare` now, before
the 0.9.0 trial on a project of their own.

```text
closed        UX-3777 (noise named as a cause, a cached element called gone, a CPU floor of 0 over nothing measured)
filed         none; UX-3840 to UX-3859 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

The two presence values are the one change that a reader of the JSON sees: an element that a run took from the cache was `disappeared` and is `not_built_in_candidate`.
`compare/v2` keeps its id, as it did when `reused` joined the same list.

## Checks

- **Mutations**: thirteen, all red ([`UX-3777`](../backlog/scenarios/UX-3777-a-comparison-tells-noise-a-cache-hit-or-an-unmeasured-part-as-a-result.md)).
- **Old against new**: 600 random pairs, verdict and gate equal on all ([script](data/round-329/old_and_new.py)). A test caught one before that: the gate for an unchanged project read the count `appeared`.
- **Verifier and breaker**: neither ran; one row by the session, no systems code.
- **Codex**: one finding, the pairs had no command; the script is now committed.

## Agents

None ran beside the session.

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | unknown | UX-3777 | compare names no noise, and no cached element as gone | 293k | 45 | 21.1 m | $3.88 |
