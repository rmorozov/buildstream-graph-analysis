# UX-1383: a dependabot pip pull request arrives with its lock

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `retro-2026-10-26.md` proposal 1, repeated in `retro-2026-11-02.md`; Ruslan filed it on the decision card, 2026-11-05 19:54 UTC | **Serves:** every dependabot pip bump, and the owner's time per bump | **Topic:** guards | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_dependabot_pip_pr_arrives_with_its_lock.py`

## Motivation

Four of four dependabot pip pull requests (`#302`, `#322`, `#332`,
`#334`) went red on `pip-audit`'s lock check, `bst-tests`' lint and
`test (3.12)` until a hand `requirements.lock` commit landed, and waited
0, 5, 9 and 1 days for it. Dependabot edits `pyproject.toml` only.

## Required Fix

A dependabot pip pull request carries a lock that `quality.yml`'s check
accepts without a hand commit: a job on `dependabot/pip/*` that runs
`make lock` and pushes it, or an ecosystem that writes the lock itself.

## Out of Scope

Auto-merging dependabot pull requests.

## Acceptance Test

The next dependabot pip pull request is green on its first CI run with
no commit but dependabot's and the lock job's.

## Decision

`.github/workflows/dependabot-lock.yml`: on a `pull_request` whose actor is
`dependabot[bot]` and whose head is `dependabot/pip/*`, run `make lock-sync`
(`UX-1384`'s `LOCK_COMPILE`, seeded, no `--upgrade` - the check's compile)
and commit `requirements.lock` alone to that branch. Dependabot-triggered
runs get a read-only token unless `permissions:` raises it, and a push
made with `GITHUB_TOKEN` starts no workflow, so after its push the job
dispatches `ci.yml` and `quality.yml` on the branch (`actions: write`): a
`GITHUB_TOKEN` dispatch does start a run, and its checks land on the lock
commit the PR shows - no personal token or secret (owner's call, 2026-11-27).
Not `pull_request_target`: no base-branch
token is needed, and none is handed to the PR's tree.
`test_no_workflow_pushes_to_the_default_branch.py` admits
`refs/heads/dependabot/pip/` literally. Once someone else commits,
Dependabot stops rebasing the PR on its own - as with every hand lock so far.

## Outcome

Gap, PR #349 (`01465455`, hypothesis 6.170.14 -> .17, ruff 0.17.3 -> .6),
merged with `UX-1384` in a scratch worktree: `make lock-check` -> rc 2;
its four reds on GitHub: `pip-audit`, `test (3.12)`, both `bst-tests`.
Same tree, `make lock-sync` -> `requirements.lock` moves exactly
`hypothesis==6.170.17` and `ruff==0.17.6`; `make lock-check` -> rc 0.

Close: `python3 -m pytest -q -p no:xdist tests/unit/test_a_dependabot_pip_pr_arrives_with_its_lock.py` -> 5 passed
(the push step's own shell against a bare remote: a moved lock is
committed alone with a tracked stray edit present; an agreeing lock pushes nothing).

| mutation | count |
|---|---|
| D1 the `dependabot/pip/` condition dropped | 1 failed, 4 passed |
| D2 `lock-sync` with `--upgrade` | 1 failed, 4 passed |
| D3 `git commit -a` instead of the lock alone | 1 failed, 4 passed |
| D4 the push removed | 1 failed, 4 passed |
| D5 the agree test inverted | 2 failed, 3 passed |
| D6 the checkout token is `github.token` alone | 1 failed, 4 passed |
| reverted | 5 passed |

Owner review of #352: the token reached the job that runs `make lock-sync` on
Dependabot's tree. Now `generate` checks out the event's head sha with
`persist-credentials: false`, no secret and `contents: read`, and uploads the lock;
`publish` holds the token, runs no project code, fetches the branch, leaves it alone
if it moved past that sha, and commits the downloaded lock alone. 7 passed:

| mutation | count |
|---|---|
| D7 `persist-credentials: false` dropped | 1 failed, 6 passed |
| D8 `generate` checks out `github.head_ref` | 1 failed, 6 passed |
| D9 the secret passed to `generate`'s checkout | 1 failed, 6 passed |
| D10 `publish` runs `make lock-sync` | 1 failed, 6 passed |
| D11 the head check removed | 1 failed, 6 passed |
| D12 `git commit -a` | 1 failed, 6 passed |
| reverted | 7 passed |

Owner's call (2026-11-27): no personal token. `publish` pushes with `GITHUB_TOKEN` and then
runs `gh workflow run ci.yml|quality.yml --ref <branch>`; both declare `workflow_dispatch`.
Evidence a dispatched run reaches the PR: #336's head `f5dbc365` carries the dispatched
`capture` check (run 41242571111) among its pull-request checks; `main` has no branch
protection naming required checks. A dispatched `ci.yml` run takes the non-PR shape - four
Pythons and the bst jobs, no adopt job (those need `push`). Guard -> 8 passed:

| mutation | count |
|---|---|
| D13 the dispatch loop removed | 1 failed, 7 passed |
| D14 `ci.yml` without `workflow_dispatch` | 1 failed, 7 passed |
| D15 `actions: write` dropped | 1 failed, 7 passed |
| D16 the dispatch moved before the head check | 2 failed, 6 passed |
| reverted | 8 passed |

The Acceptance Test is the runner's: the next dependabot pip PR green on
its first run; the row stays open until then.

### Read on PR 446 (round 342, 2026-12-27)

PR 446 is the first dependabot pip pull request since. It holds dependabot's commit `d72ba9ac6` and the lock job's `f2eba2be4`, and no other. Checks on `f2eba2be4`:

```text
pip-audit, sizes, test (3.11), (3.12), (3.13), (3.14), bst-tests (ubuntu-26.04), bst-examples    success
bst-tests (ubuntu-24.04)                                                                          2 failed, 21591 passed, 134 skipped
```

The four reds of the Motivation were the lock's, and none is there. The two that are there are one test,
`test_a_minted_pools_books_hold_under_every_fault.py::test_a_seeded_fault_leaves_the_minted_pools_books_whole`: a wait past its bound, 0.08 s and 1.05 s.
It touches neither package. `UX-2697` and `UX-3295` have since reworked that bound on main.

**Deviation from the Acceptance Test:** "green on its first CI run" did not happen, for a cause that is not the lock's. What the row is for, a lock that arrives with no
hand commit, did. Merging PR 446 is the owner's decision and not part of this row.
