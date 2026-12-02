# UX-1498: the Codex merge gate matches `gh api` PUT on `pulls/<n>/merge`, and `gh pr merge` passes it

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-1490 | **Found by:** review 42 (2026-12-01) | **Serves:** every round PR | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

`.claude/hooks/codex_before_merge.py` reads one endpoint shape
(`TARGET`: `repos/<repo>/pulls/<n>/(merge|ccr/auto_merge)` with a PUT).
`UX-1490`'s Outcome names the limit, a merge from the GitHub UI, and no other.

```text
$ python3 scratchpad/hookprobe.py "$PWD"       # PreToolUse payload per command, hook exit code
escape  gh api -X PUT repos/.../pulls/361/merge  (BGA_CODEX_BLOCKED set)  -> 0, "CODEX GATE BYPASSED"
ls                                                                        -> 0
gh api repos/.../pulls/361  (a GET)                                       -> 0
gh pr merge 361 --squash                                                  -> 0, no output
```

`gh pr merge` is the ordinary merge command and goes through GraphQL, so no
path in the hook sees it. `codex-reviews.md` ("The merge waits") says the
hook refuses *a session's merge call* and then lists the two REST shapes, so
a reader takes the gate for complete.

## Required Fix

The hook refuses `gh pr merge` (and `gh pr merge --auto`) for a PR number or
branch it can resolve with the same `dev_codex_status.py` call, or
`codex-reviews.md` says the two shapes are all it sees and the session's
brief names the one merge command to use.

## Out of Scope

Merges the session does not make: the GitHub UI, the merge queue, a bot.

## Acceptance Test

`test_a_merge_waits_for_codex.py` feeds `gh pr merge 361`, `gh pr merge
--auto 361` and a quoted variant a failing status, and finds exit 2; a
hook that matches only the REST path reddens it.
