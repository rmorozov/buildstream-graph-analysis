# UX-2411: main is unprotected, so a pull request merges ahead of its own checks

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the workflow review of 2026-12-19 and its advisor pass (Ruslan's thread "Review agentic workflow cost and speed"; doc https://claude.ai/artifact/4Tzjvg2kazhEvMBWofGuou) | **Serves:** the merge gate CLAUDE.md names (`UX-995`) | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; a repository setting, read by nothing

## Motivation

`gh api repos/rmorozov/buildstream-graph-analysis/branches/main/protection` answers 404 "Branch not protected"
(2026-12-19). "CI gates the merge" is a convention: #427 merged at 14:51Z on 2026-12-19 while its CI and Codex pass 5
were open, and the next push run on main (`b1386cad`) failed in `test (3.11)` and `bst-tests (ubuntu-26.04)`.

## Decomposition

surfaces: the repository's branch protection (the owner's setting), `tools/dev_codex_status.py` or a sibling reader, `docs/contributing/rules.md`
guards: protection absent; protection present without the required contexts
gap: the rule has no mechanism and no reader
track: judgement

## Required Fix

1. The owner requires the pull request's `test (3.12)`, `bst-tests` and `Quality` contexts on the head sha of `main`.
2. A reader prints the protection's required contexts, and the steward's merge step refuses when it is absent.

## Out of Scope

Required reviews; a merge queue; which contexts a docs-only pull request needs beyond `docs-lane`.

## Acceptance Test

The reader prints the three contexts on the live repository; pointed at a branch with no protection it exits non-zero.
The owner's setting is the close, and its 200 response is pasted.
