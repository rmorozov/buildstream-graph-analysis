# UX-1490: Codex is never asked, so no round PR since #340 got its review

**Priority:** High | **Status:** 🟢 Done | **Depends on:** `UX-1369`, `UX-1388` | **Found by:** Ruslan, 2026-12-01 13:17 UTC ("I don't know why asking @codex review in PR is not happening in our PRs"); the workflow review of that day | **Serves:** every round PR | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_merge_waits_for_codex.py`, `tests/unit/test_the_codex_review_is_read_from_github.py`

## Motivation

`codex-reviews.md` step 1 says Codex reviews a PR by itself when it is
marked ready, so no comment is posted. It never did here:

```text
#339  ready 08:24  no review in 36 min; `@codex review` at 09:01 answered
#340  ready 11:52  no review in 31 min; `@codex review` 12:23:23, summary 12:23:37 (14 s)
#341..#362        0 `@codex review` comments, 0 Codex comments, reviews or reactions
#352 #353 #354    merged 9 s, 43 s, 8 s after ready
```

The fallback ("if nothing arrives, comment once") needs a session to
come back; one that marks ready and ends its turn never does. No agent,
skill or hook names Codex (`grep -ril codex .claude/` prints nothing).

## Required Fix

1. `dev_codex_status.py <pr> --ask` posts `@codex review` when the head
   wants a review and no request follows the head commit; dependabot PRs
   and PRs with no code are exempt and exit 0.
2. A `PreToolUse` hook refuses a session's merge call (`pulls/<n>/merge`
   with PUT, or `ccr/auto_merge`) while `dev_codex_status.py <n>` exits
   non-zero, unless the command carries `BGA_CODEX_BLOCKED=<where it is
   recorded>`.
3. The procedure, CLAUDE.md and the rules card say so.

## Out of Scope

Codex's own automatic-review toggle (the owner's Codex settings, not
the repository); a CI check for the review.

## Acceptance Test

`python3 -m pytest -q -p no:xdist tests/unit/test_a_merge_waits_for_codex.py tests/unit/test_the_codex_review_is_read_from_github.py`
in this checkout: green, and each mutation in the Outcome reddens it.

## Outcome

Gap: the timeline and comment reads in the Motivation, 2026-12-01 13:20 UTC,
over `gh api repos/rmorozov/buildstream-graph-analysis/issues/<n>/{comments,timeline,reactions}`
for #339..#362.

Close, live on `52e2c13b` (read-only; nothing posted):

```text
$ python3 tools/dev_codex_status.py 362
#362 head 8a03c24be4; marker says {}
  FAIL: no Codex code review on this PR - run `dev_codex_status.py <pr> --ask`   rc=1
$ python3 tools/dev_codex_status.py 349
#349 head ccb970778a: a dependabot PR; no Codex review is wanted                 rc=0
$ echo '{"tool_input":{"command":"gh api -X PUT repos/rmorozov/buildstream-graph-analysis/pulls/362/merge"}}' \
    | .claude/hooks/codex-before-merge.sh
Blocked: #362 has no finished Codex review of its code (UX-1490).                 hook_rc=2
```

Acceptance Test: 24 passed.

| mutation | reddened | count |
|---|---|---|
| hook: a PUT never counts (`if method:` -> `if False:`) | refused, passed-after-review | 5 failed |
| hook: any status passes (`if code == 0:` -> `if True:`) | `test_a_merge_with_no_review_is_refused`, empty escape | 4 failed |
| hook: every command escaped | same | 4 failed |
| tool: any request counts, however old | `test_a_request_after_the_head_commit_is_not_repeated` | 1 failed |
| tool: dependabot not exempt | `test_dependabot_and_no_code_prs_want_no_review` | 1 failed |
| tool: moved code wants no new review | `test_a_missing_or_stale_review_asks_and_an_open_finding_does_not` | 1 failed |
| reverted | — | 24 passed |

Deviation: the hook sees a session's merge only; a merge from the GitHub
page is the owner's and passes, as `UX-762`'s push hook says of its channel.

Codex on `cdfb37a5` (#363): `merge_target` read the method only within six
words of the endpoint, so `gh api -X PUT -H A:a -H B:b -H C:c -H D:d .../pulls/362/merge`
returned None and merged ungated. Fixed: the method is read anywhere in the
endpoint's own command (split on separators, a line continuation joined).
Three cases added (eight words apart, `--method=PUT`, a PUT in another
command than the merge path); 21 passed.

| mutation | reddened | count |
|---|---|---|
| line continuation not joined | the eight-words-apart case | 1 failed |
| `--method=PUT` not read | its case | 1 failed |
| segments never reset, so another command's PUT counts | `test_everything_else_is_not_read` | 1 failed |

First live `--ask`, #363 at ready (2026-12-01 18:30): `HTTP Error 415:
Unsupported Media Type` - the POST carried no `Content-Type`. Fixed in
`request_for`; `test_the_request_is_a_json_post_of_the_ask` reddens with
the header removed (1 failed, 21 passed). Re-run: `asked: .../pull/363#issuecomment-7321052601`.
