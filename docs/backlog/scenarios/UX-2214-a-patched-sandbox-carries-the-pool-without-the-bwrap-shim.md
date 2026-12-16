# UX-2214: a patched sandbox carries the pool into the build without the bwrap shim

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-2212 | **Found by:** Ruslan, 2026-12-15 (the BuildStream integration analysis) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

The pool reaches the recipe today only through the `bwrap` shim on PATH below `buildbox-run`, which a runner can
hide (the nix `buildbox-run` wrapper did, `UX-1009`). Under the patch, `_execute_action` can pass the pool itself:
`buildbox-run --bind-mount=src:dst` exists behind the `bind-mount` capability, and the environment can be set on
the Action's `Command`.

## Decomposition

surfaces: the launcher module (`SandboxBuildBoxRun._execute_action`), `tools/native_trace/bwrap_shim.py` (which
injection it keeps), `docs/design/jobserver-protocol.md` (auth styles)
guards: a patched local build's `MAKEFLAGS` names the bound FIFO; element cache keys equal stock's; a remote
execution sandbox gets nothing
gap: the pool's path into the sandbox depends on PATH order
track: from UX-2210's Decision

## Required Fix

For local execution only, the patch adds `--bind-mount=<fifo>:<sandbox path>` and the auth to the Command's
`MAKEFLAGS` (`environment-nocache`, so no cache key moves). With remote execution it adds nothing, because the
Action digest feeds the remote action cache.

## Out of Scope

Per-element caps (the in-sandbox `relay N` stays).

## Acceptance Test

`tests/unit/test_the_patched_sandbox_keeps_cache_keys.py`: `bst show --format %{full-key}` over examples/13 reads
the same keys stock and patched, and the patched Action's `MAKEFLAGS` names the bound FIFO; mutation: put the auth
in `environment` instead and the key comparison reds (container).
