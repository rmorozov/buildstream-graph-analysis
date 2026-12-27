# UX-4007: a capture does not say which release it is of

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 337, the first slice of [`UX-3746`](UX-3746-no-answer-says-how-build-cost-moved-across-releases.md) (Ruslan's choice, 2026-12-27) | **Serves:** R7, R8 | **Topic:** store | **Area:** tools | **Shape:** judgement | **Reading:** container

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

## Outcome (round 337, 2026-12-27)

**Premise:** held: `main` at `590095d8a` reads neither the variable nor the flag.

**Real captures:** `bga snapshot` around BuildStream 2.8.2, three builds of a two-element project that the script writes: 27.0.0, 27.1.0, and one that declares nothing (the
`Plane 2:` lines on stderr left out):

```text
$ V=<a venv with BuildStream 2.8.2> bash docs/audits/data/round-337/release_capture.sh /tmp/rc
snapshot exit 0
snapshot exit 0
snapshot exit 0
{'release': '27.0.0', 'build_class': {'type': 'night', 'variant': {}}}
analyze: Build class: night Release: 27.0.0
{'release': '27.1.0', 'build_class': {'type': 'night', 'variant': {}}}
analyze: Build class: night Release: 27.1.0
{'release': 'no key', 'build_class': 'no key'}
analyze:
bundle: Release: 27.1.0
compare: {'status': 'same', 'differing': [], 'missing': []}
```

**Mutations** (12 tests, all green before and after):

```text
the name also in build_class     5 failed      left out of bst_extract_run      2 failed
the variable not read            3 failed      left out of bst_run_context      4 failed
the variable over the flag       2 failed      exported under its own name      1 failed
a blank kept                     2 failed      not loaded / not printed         1 failed each
```

**Deviation:** `--release` is on `bga extract` and `bga run-context`, not on `bga snapshot`, as the build type is. The real capture's anonymized export was refused for another member (`UX-4009`),
so the replacement of the name is held by the policy's own test.
