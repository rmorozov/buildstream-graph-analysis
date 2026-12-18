# UX-1498: the Codex merge gate matches `gh api` PUT on `pulls/<n>/merge`, and `gh pr merge` passes it

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-1490 | **Found by:** review 42 (2026-12-01) | **Serves:** every round PR | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_merge_waits_for_codex.py::test_a_merge_with_no_review_is_refused`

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

## Outcome (round 199, 2026-12-05) — 🟢 Done

**Premise:** held — every `gh pr merge` spelling passed the hook on main.

### The gap, measured

```text
$ python3 probe.py codex_before_merge   # decide() per command, status stubbed red; main 3ca511e7
gh pr merge 361 --squash                         -> 0
gh pr merge --auto 361                           -> 0
gh pr merge '#361'                               -> 0
gh pr merge --squash                             -> 0
gh pr merge -R bst-perf-tools/bga-bench 361      -> 0
```

The hook read the REST endpoint alone, so the ordinary merge command never reached `dev_codex_status.py`.

### After

```text
gh pr merge 361 --squash                         -> 2
gh pr merge --auto 361                           -> 2
gh pr merge '#361'                               -> 2
gh pr merge --squash                             -> 2
gh pr merge -R bst-perf-tools/bga-bench 361      -> 0
$ python3 -m pytest -q -p no:xdist tests/unit/test_a_merge_waits_for_codex.py
101 passed
```

A number, `#n` or a pull URL is checked like the REST merge; a branch or no operand is refused until it names
the number; `--disable-auto`, `--help` and another repository pass; every merge in a compound command is checked.
Through the real `.sh` wrapper, `gh pr merge --squash` exits 2 and the escape still prints `CODEX GATE BYPASSED`.

The round 199 breaker and six Codex passes on #388 found 15 spellings that passed: a path, `bash -c`/`-lc`/`-o x -c`,
`eval`, `env -u X`, `timeout -s S N`, `if ...; then`, `gh -R <repo> pr merge`, `-R github.com/...`, a capital in
the owner, `--method=put`, `--body --disable-auto`, a second merge after a reviewed one. Parsing each shell form
in turn did not converge, so the gate now fails closed: any `gh ... pr merge` in a segment counts, and so does one
in a quoted word where a shell or `eval` runs, unless the segment's command only prints or records its words
(`echo`, `printf`, `grep`, `rg`, and `git` only where it records: `commit`, `log`, ...) and no executor runs in the command (`printf ... | bash`, `| xargs gh api`).
Still passed: `x=gh; $x`, an alias, `gh api graphql`'s
`mergePullRequest`, and a backtick span.

### Mutations verified red and reverted (14)

| # | mutation | reddened |
|---|---|---|
| A1 | `gh pr merge` not read (the defect) | 8 of 40 |
| A2 | `-R` / URL repository ignored | 2 of 40 |
| B3 | repository compared case-sensitively | 1 of 52 |
| B4 | `github.com/` host not stripped from `-R` | 1 of 55 |
| E1 | only the first target checked | 1 of 81 |
| E2 | `--help` read as a merge | 2 of 81 |
| G1 | no printing commands exempt | 4 of 92 |
| G2 | `gh` read only as a segment's first word | 9 of 92 |
| G3 | a quoted word read with no shell in the segment | 1 of 92 |
| G4 | a quoted word never read | 5 of 92 |
| H1 | a printing command exempt beside `\| bash` | 2 of 96 |
| H2 | a shell word printed by `printf` counts as a shell | 2 of 96 |
| I1 | `xargs` not an executor | 1 of 99 |
| J1 | every `git` subcommand exempt (`bisect run` executes) | 1 of 101 |

### Deviation from the Required Fix

None. A branch operand is refused rather than resolved: resolving it needs a network read inside a hook.
