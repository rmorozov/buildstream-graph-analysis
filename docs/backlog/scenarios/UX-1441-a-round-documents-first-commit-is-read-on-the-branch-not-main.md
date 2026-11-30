# UX-1441: a round document's first commit is read on the branch, not where the squash lands

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** CI `bst-tests (ubuntu-26.04)` on #358 at `98f8badf` (2026-11-30) | **Serves:** R8 | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_round_register_is_derived.py::TestFirstCommitDateReadsTheFilesOwnHistory`

## Motivation

`first_commit_date()` ran `git log --diff-filter=A` from `HEAD`. #358
carries #355's pre-squash history, so locally `round-177.md` first
appears on 2026-11-29, its branch commit. CI's PR merge ref follows
`main` first and reads the squash `bba757ae`: 2026-12-01 in its +0300
author date. `test_a_documents_dateline_matches_its_own_first_commit[177]`
was green under `make push-check` and red on the runner. No single
waiver could satisfy both.

## Required Fix

Read the add on `origin/main` first, where the squash is the file's
only history, and fall back to `HEAD` for a round not yet merged.

## Out of Scope

How a squash's author date is chosen.

## Acceptance Test

A synthetic repository whose `origin/main` holds a later squash of the
document reads the squash's date. One whose `origin/main` lacks the
document reads `HEAD`'s. With the waiver for round 177, the dateline
test passes locally on #358.

## Outcome (round 178, 2026-11-30) — 🟢 Done

**Premise:** held. On #358 locally, `git log --diff-filter=A --format=%ad
--date=short -- docs/audits/round-177.md` printed 2026-11-29, while the
runner reported `first committed on 2026-12-01`.

**Close measured.** `first_commit_date()` tries `origin/main`, then
`HEAD`. Round 177 now reads 2026-12-01 here, as on the runner and on
`main`. `DATE_MISMATCH_WAIVER["177"]` names that date.
`test_a_run_is_priced.py` and `test_the_round_register_is_derived.py`
read 273 passed.

| mutation | reddened |
|---|---|
| `HEAD` only, the old read | the squash clause, 1 failed |
| `origin/main` only, no `HEAD` fallback | the unmerged-round clause, 1 failed |
