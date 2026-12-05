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
86 passed
```

A number, `#n` or a pull URL is checked like the REST merge; a branch or no operand is refused until it names
the number; `--disable-auto` and another repository pass. Through the real `.sh` wrapper, `gh pr merge --squash`
exits 2 and the escape still prints `CODEX GATE BYPASSED`.

The round 199 breaker passed `/usr/bin/gh`, `bash -c '...'`, `eval '...'`, a capitalised `-R` owner and
`--method=put`; all five are read now. Codex on #388 passed `-R github.com/<owner>/<repo>`, gh's
`[HOST/]OWNER/REPO`; the host is stripped now. Its second pass passed `gh -R <repo> pr merge` and refused
`printf gh pr merge 362`: `gh` is now read only in command position, past assignments and wrappers, and `-R`
anywhere after it. Its third pass passed `env -u X gh ...`, `timeout --signal=TERM 60 gh ...` and
`--body --disable-auto`, and refused `printf bash -c '...'`: wrapper options, the body value and the shell's
position are parsed now. The boundary is the listed wrappers; `codex-reviews.md` says so. Its fourth pass: a
compound command checked only its first merge (true of two REST merges on main too), and `--help` was refused;
every target is checked now, and help passes. Its fifth: `bash -lc` - a shell's option cluster
is read for `c` now. Still passed: a backtick span (a commit message quotes them),
`x=gh; $x`, an alias, and `gh api graphql`'s `mergePullRequest`.

### Mutations verified red and reverted (15)

| # | mutation | reddened |
|---|---|---|
| A1 | `_pr_merge` not called (the defect) | 8 of 40 |
| A2 | `-R` / URL repository ignored | 2 of 40 |
| B1 | `sh -c` / `eval` string not re-read | 2 of 52 |
| B2 | `gh` matched as a literal word, not a basename | 1 of 52 |
| B3 | repository compared case-sensitively | 1 of 52 |
| B4 | `github.com/` host not stripped from `-R` | 1 of 55 |
| C1 | `-R` read only after `pr merge` | 2 of 66 |
| C2 | `gh` read in any position | 2 of 66 |
| C3 | no wrappers (`timeout`, `sudo`, `xargs`) | 3 of 66 |
| D1 | `--disable-auto` found anywhere | 1 of 78 |
| D2 | a shell or `eval` read in any position | 2 of 78 |
| D3 | wrapper options take no value | 2 of 78 |
| E1 | only the first target checked | 1 of 81 |
| E2 | `--help` read as a merge | 2 of 81 |
| F1 | only a standalone `-c` read | 1 of 86 |

### Deviation from the Required Fix

None. A branch operand is refused rather than resolved: resolving it needs a network read inside a hook.
