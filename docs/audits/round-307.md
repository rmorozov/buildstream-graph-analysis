# Round 307 - a copied command runs, and a fresh cache stays off the memory

Run on 2026-12-24 on `claude/project-thread-qhu2rh`, base main `ed29a58e3`. Lane F of the backlog overview: the four problems the first
outsider walk's fixes left (round 284).

```text
closed        UX-3410 (a copied command is quoted), UX-3411 (a wrong-typed run context is named),
              UX-3412 (--fresh-cache avoids a tmpfs), UX-3413 (one baseline on a whatif page)
filed         none; UX-3580..UX-3599 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What a reader sees

```text
                                      main                                      this round
the page's command, run in "my runs"  bga blast core.bst .../my runs/run        bga blast core.bst '.../my runs/run'
native_max_jobs is "4"                '>' not supported between ... 'float'     .../run-context.json: native_max_jobs must be a number, not "4"
whatif, element and edge together     26.0 s and 28.0 s for one build           28.0 s and 28.0 s
--fresh-cache, /tmp in memory         the cache in memory, unsaid               the cache under ~/.cache, said before the build
```

Two things are stricter. `--fresh-cache` is refused where every directory it knows is in memory, until `TMPDIR` names one. A run whose
context holds a wrong type no longer loads at all; before, some commands read it, a few with one bound left open.

## Budgets raised, for the owner's veto

- The selector's max 290 to 292 on the join with round 306, two new guards that run the CLI (`tests/unit/test_the_loop_stays_fast.py`).

## Checks

- **Verifier**: held three rows, all answered in their task files. The one that mattered: an analysis stored by an older `bga`, with a quote in
  its path, kept its author's path in an exported page.
- **Mutations**: 28, all red but one at first (a fraction for `max_jobs`), which now has its case.
- **Not measured**: a real build with `--fresh-cache` on a host whose `/tmp` is a tmpfs.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| verifier | sonnet-5-6 | high | UX-3410..UX-3413 | PASS on one, HOLD on three; all answered | 682k | 63 | 44.4 m | $2.64 |
| session | opus-5-6 | unknown | UX-3410..UX-3413 | designed, built, measured, closed | 332k | 71 | 65.3 m | $6.30 |
