# Round 199 - guards lane: UX-1498, UX-1500 and UX-1407 closed; UX-1760 filed

Run on 2026-12-05 on `claude/project-thread-1uxnu0`, off main `3ca511e71`, the guards lane of the rows the
2026-12-05 backlog overview found startable on main. Rounds 198, 200 and 201 are the make-wrapper, docs and
analysis lanes. `UX-1684` waits for PR 384, which carries its task file. The gate (`make push-check`) and the push
are the session's; this document is written before them.

```text
closed        UX-1498 UX-1500 UX-1407 (three rows)
filed         UX-1760 (breaker)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## What closed

- `UX-1498`: the Codex merge hook reads `gh pr merge <n>` (with `--auto`, `#n`, a pull URL, `-R`) like the REST
  merge and refuses one that names no number. 52 tests in `test_a_merge_waits_for_codex.py`, 5 mutations red.
- `UX-1500`: the records fetched on 2026-12-05 read the browser share at 45.0%. Browser seconds were 1,909 s at the 60.4% adopt and
  are 2,104 s now, while the unit class grew about 1,000 s. The ledger holds 48.9%, the highest of the six readings
  since, not `--adopt`'s 45.0%.
- `UX-1407`: `VERSIONED` reads `bst X.Y.Z` and `` `bst` X.Y.Z ``; three provenance entries name the lines.

## What is open

- `UX-1684`: its fix and guard are ready. They land once PR 384 brings the task file to main.

## Filed

- `UX-1760`: the claims register does not see a two-part version, and `tools/bst_extract_run.py:282,335` are
  behaviour claims written as `BuildStream 2.8`.

## Breaker

One sonnet pass on this lane's own diff. It reproduced seven hook bypasses. Five are fixed and pinned: `/usr/bin/gh`,
`bash -c`/`eval`, a capitalised `-R` owner, `--method=put`, and the backticked `bst` spelling. Still open and recorded
in `UX-1498`'s Outcome: a backtick span (commit messages quote them), `x=gh; $x`, an alias, and the GraphQL
`mergePullRequest` mutation. It also found the two-part version gap, filed as `UX-1760`.

## Agents

| role | model | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|
| breaker | sonnet-5-5, effort medium | 32k | 9 | 1.0 m | unknown |

## Lessons

1. A share is a ratio. `UX-1500` was filed against the browser seconds, but the denominator moved 32% in three days
   and closed it with no browser test touched.
2. A hook that reads a shell command reads tokens. Backticks inside a quoted commit message look like a
   substitution, so reading them would refuse ordinary commits.
