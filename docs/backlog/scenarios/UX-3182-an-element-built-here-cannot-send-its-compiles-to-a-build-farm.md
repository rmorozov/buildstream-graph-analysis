# UX-3182: an element built here cannot send its compiles to a build farm

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-2218`'s reading, round 282, 2026-12-23 | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

BuildStream 2.8.2 with an `execution-service` builds every element whole on the farm: `element.py:2900` takes
`SandboxRemote` for each one. Without it, the compiles recc sends to casd's socket run on this host. No setting keeps the
element here and sends its compiles away, which is what widens one large element past one machine.

A stand-in farm, 4 vCPU container, examples/19 (257 units), `--jobserver auto`: a second buildbox-casd on TCP, 64 jobs, 1 s
added to each action, its CPU this host's too; BuildStream called with `allow_remote=False`, the farm's CAS given the
toolchain tree by hand.

```text
recc's slot while it waits    recc in flight  giant.bst s  tokens idle  pool's books
held (recc's default)                      5         99.7         0.91  balanced
returned (RECC_USE_JOBSERVER)             66         43.9         0.09  surplus 1, not balanced
```

Commands: [3](../../audits/data/round-282-recc/commands.txt).

## Decomposition

surfaces: `tools/jobserver/bst_patch.py` or a patch point beside it, `tools/native_trace/bwrap_shim.py` (`UX-3181`'s
variable), the pool's audit
inputs: a farm; a farm that refuses; a remote action cache with local execution; the jobserver off; make 4.2's fd pair
gap: BuildStream routes the whole element or nothing
track: judgement

## Owner's choice

Ruslan, 2026-12-23: the farm runs single compiles sent by recc, not whole elements.

## Required Fix

An architect's Decision, attacked by the breaker before it is built (`UX-1904`). It settles:

1. The route. `allow_remote=False` alone fails: `Execute()` answers "The tree is not available in the local CAS or
   incomplete", since only `SandboxRemote` uploads the toolchain tree the action names as its root.
2. The slot. A recc waiting on a farm returns it, so `UX-3181`'s variable is on for such a sandbox and off for the rest. recc
   writes and reads the FIFO itself, so the books see a surplus; and nothing bounds the reccs in flight but the farm.
3. The fallback. casd's `--exec-hybrid-queue-limit` and `--exec-fallback-to-local` run actions on this host with the slot
   already returned.

## Out of Scope

Whole elements on a farm: BuildStream does that today, and the local pool has no part in it. ThinLTO backends (`UX-3180`).

## Acceptance Test

The table above again without the hand-given tree: more reccs in flight than tokens, no more compilers on this host than
tokens, the books balanced, and a farm that refuses ends in a local build or a named error (container).
