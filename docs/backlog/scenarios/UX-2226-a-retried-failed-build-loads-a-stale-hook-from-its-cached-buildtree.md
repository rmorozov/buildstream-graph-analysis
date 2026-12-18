# UX-2226: a retried failed build loads a stale hook from its cached buildtree

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-2225 | **Found by:** Ruslan, 2026-12-16: every sandbox of a retried failed build failed on `GLIBC_2.38` from `/tmp/.bst-native-trace/hook.so` under a correct prebuilt wheel; `bst artifact delete` cleared it | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

The bind at `/tmp/.bst-native-trace` is read-write and inside the sandbox root. A failed build's cached buildtree,
taken on retry, carried an older capture's host-compiled hook to that path, and the loader read it instead of this
capture's neutral one. Which BuildStream path stages it ahead of (or instead of) the bind is not yet measured.

## Decomposition

surfaces: the shim's bind arguments, the capture's preflight
guards: input classes - a fresh build, a retried failed build with a cached buildtree, a workspace build
gap: nothing checks that the hook a sandbox loads is the one staged
track: judgement: the staging order inside buildbox-run is unmeasured

## Required Fix

Reproduce on bst-examples with a failing element built twice under two captures, find what places the stale file,
and either keep the bind's contents out of the buildtree or have the hook refuse a bind that is not this capture's
(a nonce in the bind beside the hook).

## Out of Scope

BuildStream's own buildtree caching policy.

## Acceptance Test

A failed element built under a source-wheel capture, then retried under a prebuilt one, loads the prebuilt hook, or
the capture stops naming the stale file (container).

## Verification Log

Round 229, 2026-12-18, BuildStream 2.8.2 + buildstream-plugins 2.8.0, bwrap 0.9 (Ubuntu 24.04), main `3f39e7b1`. A
failing `manual` element on a static busybox runtime prints the bind's hook; capture 1 compiles plain, capture 2 with
`CC` adding `-DHOOK_PID_ONLY` (another binary). No class reproduced the stale hook:

```text
fresh build             capture 1   hook.so 36464 B  42467ee8...  bind .bga/tmp/trace-aqk4ocmh/bind
--retry-failed          capture 2   hook.so 36296 B  9f96d675...  bind .bga/tmp/trace-<new>/bind   (the new hook)
workspace, retried      capture 1   36464 B;  capture 2 "Incremental build", 36296 B                (the new hook)
$ find ~/.cache/buildstream/cas -type f \( -size 36464c -o -size 36296c \)                        (nothing)
$ bst shell --build --use-buildtree fail.bst -- ls -la /tmp /tmp/.bst-native-trace
ls: /tmp/.bst-native-trace: No such file or directory                                       (/tmp is a tmpfs)
```

BuildStream caches a failed build's whole sandbox root (`element.py`, `buildrootvdir = sandbox_vroot`) and stages it
only for `bst shell --use-buildtree`; an incremental workspace build imports the build-root alone. The CAS never held
either hook's bytes. UX-2225's Outcome reads Ruslan's error text as a hook linked against libc: a capture-time compile
or a pre-0.7.1 prebuilt. Open: the capture's own line on that run ("Using the wheel's prebuilt trace hook" or
"Compiling the trace hook"), its bga version, and the exact retry command.
