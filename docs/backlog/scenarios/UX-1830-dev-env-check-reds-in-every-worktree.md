# UX-1830: dev_env_check.py reds in every agent worktree because bga resolves to the main checkout

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 202's six implementer tracks and nine verifiers | **Serves:** process | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `process` · ours

**Guard:** `tests/unit/test_the_env_check_catches_a_repoint.py`

## Motivation

Every worktree agent ran `tools/dev_env_check.py` as its brief says and read "`import bga` resolves to the main
checkout", with a suggestion to `pip install -e .` from the worktree - which the implementer agent's own brief forbids
(round 109). Fifteen agents in round 202 each spent a step deciding to ignore it.

## Decomposition

surfaces: `tools/dev_env_check.py`
guards: a worktree run reads ok when bga resolves to its main checkout
gap: the check cannot tell a worktree from a stale install
track: bounded

## Required Fix

In a worktree of this repository, `bga` resolving to the main checkout reads ok with a one-line note.

## Out of Scope

A real stale install outside the repository.

## Acceptance Test

dev_env_check.py in a `git worktree` reads ok; a bga outside the repository still reds. Mutation: the worktree test removed (red).

## Outcome (round 342, 2026-12-27) — 🟢 Done

**Premise:** held.

### The gap, measured

`git worktree add --detach /tmp/wt1830 HEAD`, then in it `python3 tools/dev_env_check.py`, before and after:

```text
env check failed:
- `import bga` resolves to '/home/user/buildstream-graph-analysis/bga/__init__.py', not under /tmp/wt1830. A worktree `pip install -e .` repointed the shared install - restore it: ...
exit 1

env ok: bga at /home/user/buildstream-graph-analysis/bga/__init__.py (the main checkout's, which its worktrees share), node 22
exit 0
```

A worktree's `.git` is a file that names the main checkout. The check reads it and holds the install against that checkout, so an install under the worktree itself,
which is the repoint of round 109, still reds there, and the advice names the main checkout.

### Mutations verified red and reverted (3)

| # | mutation | reddened |
|---|---|---|
| E1 | a worktree is read as its own checkout | 2 failed, 24 passed |
| E2 | any `bga` is ok from a worktree | 1 failed, 25 passed |
| E3 | the note is dropped | 1 failed, 25 passed |

### Deviation from the Required Fix

None.
