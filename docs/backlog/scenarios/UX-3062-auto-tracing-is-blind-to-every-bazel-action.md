# UX-3062: `--trace-spine=auto` leaves bazel's actions unseen

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the build-system review, round 275, 2026-12-23 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_auto_traces_a_bazel_sandbox.py`

## Motivation

Bazel starts its actions with an environment of its own: `LD_PRELOAD`, `MAKEFLAGS` and `BST_TRACE_LOG` are unset in them.
Bazel 9.0.0 in bwrap, two dozen C compiles:

```text
tracer      gcc processes seen     wall
hook        24 (toolchain probes)  17.8 s     none of the build's own actions
spine       51                     18.3 s     all of them
```

`auto` asks the census whether a static binary is staged. Bazel's sandbox stages none, so the element runs hook-only and
its report lists the probes as if they were the build.

## Decomposition

surfaces: `spine_for_element` and its call in `tools/native_trace/bwrap_shim.py`, `format_census_coverage`'s sentence, `spine_policy`'s
inputs: kind `bazel_build` with and without a kinds map; a script that runs `bazel`, `/usr/bin/bazel`, `bazelisk`; `mkdir bazel-out`;
policies off, on, auto
journey: capture a build with a bazel element
gap: the policy knows one way of being blind, and this is a second
track: bounded

## Decision

`Route:` under `auto`, a sandbox whose command text names `bazel` or `bazelisk` as a program word, or whose kind is
`bazel_build`, is traced whatever the census says. A word too many costs one element the spine's price; one too few hides a build.
`Rejected:` `--action_env=LD_PRELOAD`: it sees the same 51, and enters every action's key. Tracing by kind alone: the kinds map is
written only with the jobserver on.
`Files:` `tools/native_trace/bwrap_shim.py`, `tools/bst_native_build_tracer.py`, `tests/unit/test_auto_traces_a_bazel_sandbox.py`
`Guard:` the shim's argv for each input, spine or not
`Mutation:` return the census's verdict first; match `bazel` anywhere in a word
`Class:` product
`Invariant:` `off` and `on` are unchanged; the command, its status and its cache key are what they were
`Proof:` a BuildStream 2.8.2 build of an element that runs real bazel, `--trace-spine=auto`: its compiles are in the report.

## Attacks

- Medium: spellings the pattern missed (`$BAZEL`, `${BAZEL:-bazel}`, `bazelw`, `bazel.sh`, `bazel-real`, `bazel>log`). Fixed. A
  `make` or a script that runs bazel is `UX-3063`'s to name.
- Medium: bazel's server is detached when the command ends: a START, no END, its CPU not in the report; no hang (the spine
  returned in 7 ms with the server alive). Accepted.
- Medium: an unbalanced quote raises in `sandbox_commands`. The words are matched raw, so nothing is parsed.
- Medium (code): with `bst show` running beside bst the kind can land after the spine is chosen. Accepted: the stock plugin's
  command names bazel, so only a `bazel_build` whose commands were replaced by a script is missed, and `UX-3063` names it.

## Required Fix

The Decision's route.

## Out of Scope

Bazel reached through a script the sandbox command does not name: `UX-3063` says so from what the hook saw. A pool client for bazel.

## Acceptance Test

A sandbox running bazel carries the spine under `auto` with a clean census verdict, and one that names `bazel-out` alone does
not. Each mutation reddens it.

## Outcome (session, 2026-12-23)

**Premise:** held. BuildStream 2.8.2 building one element that runs bazel 9.0.0, `--trace-spine=auto`:

```text
tree       gcc processes in the report   of the build's own sources   wall
f49a4c261  25                            0                            17 s
branch     77                            14                           18 s
```

The element's cache key is 80096ae4 on both.

### After

Under `auto` a command that names bazel, or a `bazel_build` element, gets the spine whatever the census says.

### Mutations verified red and reverted (4)

| # | mutation | reddened |
|---|---|---|
| M1 | the census's verdict first | `test_auto_traces_a_bazel_sandbox.py` |
| M2 | `bazel` anywhere in a word | `test_auto_traces_a_bazel_sandbox.py` |
| M3 | the kind not read | `test_auto_traces_a_bazel_sandbox.py` |
| M4 | the census line's sentence kept | `test_auto_traces_a_bazel_sandbox.py` |

### Deviation from the Required Fix

None.
