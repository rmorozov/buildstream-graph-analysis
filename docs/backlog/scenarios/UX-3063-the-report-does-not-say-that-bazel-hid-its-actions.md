# UX-3063: the report does not say that bazel hid its actions, nor that no job limit reached it

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-3062 | **Found by:** the build-system review, round 275, 2026-12-23 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_bazel_client_is_named_in_the_report.py`

## Motivation

A capture without the spine, over a bazel element, ends in "LD_PRELOAD had nothing to miss". The hook saw the bazel client and none
of its actions. And `bazel_build` (buildstream-plugins-community) passes no `--jobs`: bazel takes every core whatever
`max-jobs` says. 12 one-second genrules on 4 cores ran 4 at once by default and 2 with `--jobs=2`.

`--jobs=%{max-jobs}` is the wrong advice. BuildStream 2.8.2 puts a command's text in the cache key, so it changes with the host:

```text
$ bst --max-jobs N show --format '%{name} %{full-key}' a.bst b.bst
            a.bst  --jobs=%{max-jobs}   b.bst  --jobs=${JOBS}, JOBS in environment-nocache
max-jobs 4  a406159e                    3f9ade04
max-jobs 8  94b89115                    3f9ade04
```

## Decomposition

surfaces: `Plane2Fold`, `_format_stream_coverage`, `_format_static_census` in `tools/bst_native_build_tracer.py`; `bga/plane2.py`,
`bga/disclosure.py`, `bga/schemas.py`
inputs: a client with and without `--jobs`, an argv cut before its end, a client seen by both tracers and by the hook alone, a
`bazel info`; no bazel
journey: read a capture with a bazel element
gap: absence printed as nothing to miss
track: judgement

## Decision

`Route:` the fold counts, per element, the bazel clients that build (`build`, `test`, `run`, `coverage`), those no spine saw, and
those whose whole argv has no `--jobs`. The report publishes `bazel` when there is one, and its text says which elements' actions
are missing, how to see them, and how to bound them without moving the key.
`Rejected:` a verdict from `peak > max-jobs`: `outside the pool` says it already, for a capture that has a peak.
`Files:` `tools/native_trace/bazel_clients.py`, `tools/bst_native_build_tracer.py`, `bga/plane2.py`, `bga/disclosure.py`,
`bga/schemas.py`, `docs/guides/json-contracts.md`, `tests/unit/test_a_bazel_client_is_named_in_the_report.py`
`Guard:` a trace text per input, through `summarize`, the shards and `_format_text`
`Mutation:` drop the coverage test; count a cut argv as having no `--jobs`
`Class:` product
`Invariant:` a JSON report with no bazel is byte-identical; a cut argv claims nothing
`Proof:` the builds of UX-3062, with the spine off and `auto`: named as missing in the first, not in the second.

## Attacks

- High: the spine cuts a command line at 4,095 bytes and marks no cut, so 300 targets hid a `--jobs`. Fixed: that length is a cut.
- Medium (code): it cuts bytes, not characters, and strips trailing blanks. Fixed: 4,000 bytes or more reads as cut.
- Medium (verifier): under `auto` with another element traced, the note beside it still said nothing was missed, and `auto`
  was the advice for a script `auto` cannot read. Fixed: no such note beside a hidden client; `on` is named.
- Low (code): `bazel --output_base build info` reads the option's value as the command. Accepted.
- Medium: `bazel help build` and `query build` counted as builds. Fixed: the first command word decides.
- Medium: `--jobs=auto` and `--jobserver` counted as a bound. Fixed: a number does. A `.bazelrc` is named in the text.
- Reasoned: a bazelisk that forks bazel counts as two clients; the counts name elements, no total is claimed.

## Required Fix

The Decision's route.

## Out of Scope

A width read from `.bazelrc`: the text says "on its command line".

## Acceptance Test

A hook-only bazel client is named with its element and `--trace-spine=auto`; a traced one is not. One without `--jobs` gets the
nocache form of the advice. Each mutation reddens it.

## Outcome (session, 2026-12-23)

**Premise:** held, and the first advice was wrong: `--jobs=%{max-jobs}` moves the key with the host's width (Motivation).

### After

The builds of `UX-3062`: with the spine off the report names `bz.bst` as missing its actions; under `auto` it does not. An
element with `JOBS: "%{max-jobs}"` in `environment`, `JOBS` in `environment-nocache` and `--jobs=${JOBS}` builds under
`--jobserver 4`, rc 0, with no width warning, and its key is 3f9ade04 at `--max-jobs` 4 and 8.

### Mutations verified red and reverted (8)

| # | mutation | reddened |
|---|---|---|
| M1 | every client counts as hook-only | `test_a_client_is_counted` |
| M2 | a cut argv has no `--jobs` | `test_a_client_is_counted` |
| M3 | the spine's cut not known | `test_a_client_is_counted` |
| M4 | any verb anywhere | `test_what_builds_nothing_is_not` |
| M5 | "nothing was missed" still said | `test_no_line_says_nothing_was_missed_beside_a_hidden_client` |
| M6 | the keyed spelling in the advice | `test_the_text_says_what_is_missing_and_how_to_bound_it` |
| M7 | characters, not bytes | `test_a_client_is_counted` |
| M8 | the shards' counts not added | `test_the_shards_add_their_clients` |

### Deviation from the Required Fix

`bga/schemas.py` and `docs/guides/json-contracts.md` are unchanged: the key is in the Plane 2 report, whose reader is `bga/plane2.py`.
