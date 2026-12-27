# UX-4007: a capture does not say which release it is of

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 337, the first slice of [`UX-3746`](UX-3746-no-answer-says-how-build-cost-moved-across-releases.md) (Ruslan's choice, 2026-12-27) | **Serves:** R7, R8 | **Topic:** store | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_capture_names_its_release.py`

## Motivation

A capture records its commit, build class and host, and nothing that names a release, so no later command can group a store by release. Each capture taken without the name is lost to that question.

## Decomposition

surfaces: `tools/_run_context_common.py`, `tools/bst_extract_run.py`, `tools/bst_run_context.py`, `bga/ingest/`, `bga/analyzer.py`, `bga/report/text.py`, `bga/schemas.py`, `bga/disclosure.py`, the spec's Part 32.1, `docs/guides/cli.md`, `docs/guides/ci-comment.md`
inputs: the flag, the variable, both, neither, a blank; two releases of one class; a bundle, plain and anonymized
track: bounded

## Required Fix

`BGA_RELEASE`, or `--release` on the two producers, is kept as `release` in `run-context/v9`, beside `build_class` and not in it. `bga analyze` prints it. Undeclared, nothing changes.

## Out of Scope

Comparing releases (`UX-4008`). A flag on `bga snapshot`: the build type has none either.

## Acceptance Test

A capture by each producer keeps the name and an undeclared one has no key; a night of a new release is judged against the band of the old one's nights; an anonymized export replaces the name.
Mutations: put the name in `build_class`; export it as it is; leave it out of one producer.
