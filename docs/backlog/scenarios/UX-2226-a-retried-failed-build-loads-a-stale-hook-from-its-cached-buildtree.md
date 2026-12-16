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
