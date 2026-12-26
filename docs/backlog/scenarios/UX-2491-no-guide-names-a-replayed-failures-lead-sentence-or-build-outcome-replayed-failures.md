# UX-2491: no guide names a replayed failure's lead sentence or `build_outcome.replayed_failures`

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** architecture review 54, 2026-12-20 | **Serves:** a user whose report opens with a failure bst replayed from its cache | **Topic:** docs | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3778; the guard is that row's

## Motivation

Round 235 (lane F) closed `UX-2226`: a failed element bst replayed from its cache now leads the report with
"`X`'s failure was replayed from BuildStream's cache: it is an earlier build's error and no sandbox ran for it under
this capture; `bst build --retry-failed` reruns it" (`bga/replayed_failure.py`, read by `findings.py` and
`report/text.py`), and the run context carries `build_outcome.replayed_failures`. No guide says either:

```text
$ git grep -c "build_outcome\|replayed from BuildStream" -- docs/guides docs/design; echo rc=$?
rc=1
$ git grep -n "replayed_failures" -- bga | wc -l
5
```

`real-project.md:642-644` says a failed build is called out before any efficiency figure and stops there; the
`build_outcome` block (`failed_count`, `failed_elements`, `interrupted`, since `UX-54`) is in no guide either.

## Decomposition

surfaces: `docs/guides/real-project.md` (How to read it), `docs/guides/json-contracts.md` (the run context's keys)
guards: none; `test_the_documents_keep_up_with_the_contracts.py` reads published schema keys, and `build_outcome` is not one
gap: shipped behaviour with no sentence; the source is `bga/replayed_failure.py` and `bga/disclosure.py:359-362`
track: judgement

## Required Fix

One sentence in `real-project.md` beside the failed-build line: a replayed failure is named first, as an earlier
build's error, with `--retry-failed`. One row in `json-contracts.md` for `build_outcome`'s four keys, or a dated line
saying the block is internal.

## Out of Scope

The replay's detection (`UX-2226`'s Pipeline-header read); the viewer.

## Acceptance Test

`git grep -c "replayed_failures" -- docs/guides` reads at least 1, and `test_docs_links_and_commands.py` is green.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3778`](UX-3778-four-shipped-answers-and-switches-are-in-no-guide.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.
