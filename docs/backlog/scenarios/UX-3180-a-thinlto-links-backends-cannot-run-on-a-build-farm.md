# UX-3180: a ThinLTO link's backends cannot run on a build farm

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-3182`, `UX-1653` | **Found by:** Ruslan, 2026-12-23 (recc with a shared cache first, remote execution after it) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`--jobserver-lto=dtlto` (`UX-1651`, `UX-1652`) starts one clang per backend, each under a pool token, all on this host. An
LLVM-sized link is one job on the critical path, and its backends are the part a farm could take: lld hands the distributor a
JSON file with each job's command line, inputs and outputs (LLVM's `docs/DTLTO.md`), which is what a REAPI action needs.

## Decomposition

surfaces: `tools/jobserver/client/token.c` (`bga-token dtlto`), `wrappers/ld.lld`, the farm route `UX-3182` opens
inputs: every backend remote; some remote and some local; a farm that refuses or dies mid-link; no socket in the sandbox
gap: the distributor runs local processes only
track: judgement

## Owner's choice

Ruslan, 2026-12-23: the farm runs single actions (`UX-3182`), so a backend is one action of the link.

## Required Fix

An architect's Decision, attacked by the breaker before it is built (`UX-1904`), on three choices. Who submits the action:
`recc`, `trexe` (both in the pinned buildbox closure, neither tried on a `-fthinlto-index=` compile), or the distributor
itself. What bounds the backends in flight, since a waiting one needs no local token. Whether an action cache can hit:
job paths carry lld's pid ([graph-narrowing.md](../../design/graph-narrowing.md) §7).

## Out of Scope

Caching ThinLTO backends on one host (`UX-1814`). Making DTLTO the default.

## Acceptance Test

On a 12-module link against a second buildbox-casd as the farm (`UX-2278`): the output is byte-identical to the local
one, the backends run in the farm, the link holds one token while it waits, and a farm stopped mid-link ends in local
backends or a named error, never a hang (container).

## Notes

Round 287, 2026-12-24: what bounds the backends in flight has an answer to reuse. `UX-3182`'s Decision lends a waiting compile's token
against a farm token; the distributor holds one token a backend and can do the same.
