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

**Premise:** held. BuildStream 2.8.2, bazel 9.0.0, gcc 13, 4 cores, one capture per tree in a cache of its own:

```text
$ python3 -m tools.bst_native_build_tracer run --trace-spine=auto --raw-log trace.log proj report.json \
    -- bst --no-interactive --max-jobs 4 --builders 1 build bz.bst
$ python3 gccs.py trace.log
tree       gcc processes   compiling the build's own sources   distinct sources   wall
f49a4c261  25              0                                   0                  17 s
branch     52              25                                  14                 18 s
```

`bz.bst` is `manual`, over an import of the host's `/usr`, bazel and python:
`bazel --output_user_root=/tmp/bz build --repository_cache=$PWD/repo_cache --repo_contents_cache= //:all_o //c:app`.

```text
BUILD    [genrule(name="o%d"%i, outs=["o%d.o"%i], srcs=["a.c"], cmd="gcc -O2 -c -o $@ $(location a.c); sleep 1") for i in range(12)]
         genrule(name="all_o", srcs=[":o%d"%i for i in range(12)], outs=["all.o"], cmd="gcc -r -nostdlib -o $@ $(SRCS)")
c/BUILD  [cc_library(name="l%d"%i, srcs=["l%d.c"%i], linkstatic=1) for i in range(12)]
         cc_binary(name="app", srcs=["main.c"], deps=[":l%d"%i for i in range(12)])
gccs.py  one process per pid and start of `START .* cmd=(\S*/)?gcc `, both tracers' lines as one; own: a word `a.c` or `c/*.c`
```

The genrules also echo their environment to stderr. 12 genrules, 12 libraries and `main.c` are 25 compiles of 14 sources: all of them.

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
