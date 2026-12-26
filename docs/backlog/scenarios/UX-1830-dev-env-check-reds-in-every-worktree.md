# UX-1830: dev_env_check.py reds in every agent worktree because bga resolves to the main checkout

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 202's six implementer tracks and nine verifiers | **Serves:** process | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `process` · ours

**Guard:** none — not started; the Acceptance Test names the guard to write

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
