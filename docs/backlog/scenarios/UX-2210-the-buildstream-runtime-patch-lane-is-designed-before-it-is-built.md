# UX-2210: the BuildStream runtime-patch lane is designed before it is built

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** Ruslan, 2026-12-15 (the BuildStream integration analysis) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

Ruslan, 2026-12-15: one jobserver should serve both BuildStream's `builders` and each element's `max-jobs`.
BuildStream 2.8.2 has no scheduler or sandbox plugin API (plugins are element and source kinds only), so the
experiment patches the installed `bst` at runtime from a bga launcher, leaving the wheel, the project and its
cache keys untouched. Read in 2.8.2: `builders` is the counter `_scheduler/resources.py` `Resources.reserve()`,
called from `_scheduler/queues/queue.py:228` `harvest_jobs()` over a depth-ordered heap, the slot held for the
whole build job (staging, sandbox, commit); `max-jobs` is the protected `%{max-jobs}` in the plugins'
`environment-nocache` (`MAKEFLAGS: -j%{max-jobs}`, cmake and meson `JOBS`); the sandbox is
`sandbox/_sandboxbuildboxrun.py:110` `_execute_action`, `Popen([buildbox-run ...], close_fds=True)`, its
environment inside the Action's `Command`. bga today runs two pools: the admission FIFO
(`BST_TRACE_ADMISSION_POOL`) and the vault. Argument in the analysis doc (https://claude.ai/artifact/J1mkzfpqvWVmHfXTw5PBQC).

This is a systems lane (`UX-1904`): one Decision with `Proof:` and the breaker's `## Attacks` before code.

## Decomposition

surfaces: a new launcher module under `tools/` (the patch), `tools/native_trace/bwrap_shim.py` (admission),
`tools/jobserver/controller.py` (the seed), `bga/cli.py` (the switch), `docs/design/jobserver-protocol.md`
guards: one per route row UX-2211..2215, each named in the Decision
gap: no Decision says where the builder token is taken, who holds it, or how a cancelled job returns it
track: architect, then breaker on the design; the rows UX-2211..2215 take their Files, Guard, Mutation,
Invariant and Proof from it

## Required Fix

A `## Decision` in this file covering: the launcher's entry (`buildstream._frontend:cli` in bst's own
interpreter) and its version refusal; where the builder token is taken (scheduler reservation vs the sandbox
run, `UX-2215`); the token's owner per state (ready, staging, sandbox, commit, failed, cancelled, SIGTERM,
SIGTSTP); how the pool's seed changes once the implicit slot becomes an explicit admission token (`UX-2211`);
what stays in the `bwrap` shim and what moves into the patch; the implementer model per row (`UX-1906`).

**Invariant:** every byte read from the vault is written back once, by the process that read it or by the
audit, and the pool never lends past `ceiling`.

## Out of Scope

Building BuildStream from source and the upstream proposal (`UX-2219`); casd's nested-execution pool (`UX-2218`).

## Acceptance Test

The Decision names Files, a Guard, a Mutation and a `Proof:` per route row, and `dev_breaker_due.py --design`
reads the lane's `## Attacks` with no open High (container).
