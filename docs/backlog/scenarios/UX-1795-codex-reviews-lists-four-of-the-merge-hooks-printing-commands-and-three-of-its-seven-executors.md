# UX-1795: `codex-reviews.md` lists four of the merge hook's printing commands and three of its seven executors, by hand

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 203's review pass, 2026-12-05 | **Serves:** a session reading what the Codex merge hook refuses | **Topic:** guards | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3763; the guard is that row's

## Motivation

`docs/contributing/codex-reviews.md:44-46` (`UX-1498`): the hook passes a command that "only prints or records its words
(`echo`, `printf`, `grep`, `git commit`) and no shell, `eval` or `xargs` runs beside it". The hook's sets:

```text
$ python3 - <<'PY'
import re; src = open('.claude/hooks/codex_before_merge.py').read()
for n in ('QUOTERS', 'GIT_RECORDS', 'EXECUTORS'): print(re.search(rf'^{n} = .*$', src, re.M).group(0))
PY
QUOTERS = {"echo", "printf", "grep", "rg"}
GIT_RECORDS = {"commit", "tag", "notes", "log", "show", "grep", "status", "diff"}
EXECUTORS = SHELLS | {"xargs", "parallel", "source", "."}      # SHELLS = sh, bash, dash, zsh, eval
$ echo '{"tool_name":"Bash","tool_input":{"command":"rg \"gh pr merge 5\" docs"}}' | .claude/hooks/codex-before-merge.sh; echo $?
0
```

`rg` passes and is in no sentence of the guide; `parallel`, `source` and `.` refuse as executors and are in none either.
The task file `UX-1498` (`:81`) has the fuller list; the guide a session reads first has the shorter one, and no guard
reads either against the code.

## Decomposition

surfaces: `docs/contributing/codex-reviews.md:44-46`; `.claude/hooks/codex_before_merge.py:35-40`
guards: `tests/unit/test_the_codex_review_is_read_from_github.py`
gap: the guide's lists are copies of three sets the hook owns
track: judgement — which of the hook's three sets a reader of the guide needs named is a choice

## Required Fix

`docs/contributing/codex-reviews.md` names the sets by what they are ("a printing command", "a command that runs its words") and gives the hook's
constants as the list, or a guard reads each constant's members and requires them in the sentence.

## Out of Scope

Changing which commands the hook exempts; the merge-queue and alias gaps the guide already names.

## Acceptance Test

A guard reads `QUOTERS`, `GIT_RECORDS` and `EXECUTORS` from the hook and requires every member in
`codex-reviews.md`. Mutation: a member added to `QUOTERS` (red).

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3763`](UX-3763-guards-of-the-pool-and-the-process-that-cannot-fail-on-what-they-name.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands-read): grep of codex-reviews.md against codex_before_merge.py.

```text
codex-reviews.md:47-48  (`echo`, `printf`, `grep`, `git commit`) and no shell, `eval` or `xargs`
QUOTERS = {"echo", "printf", "grep", "rg"}
EXECUTORS = SHELLS | {"xargs", "parallel", "source", "."}
```
