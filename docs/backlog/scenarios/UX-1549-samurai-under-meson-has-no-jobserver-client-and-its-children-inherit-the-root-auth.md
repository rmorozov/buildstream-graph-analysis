# UX-1549: samurai under meson has no jobserver client, and its children inherit the root auth

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1522` | **Found by:** the round-184 `UX-1522` track | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the `UX-1522` hook-based clang canary is the pattern, named when written

## Motivation

`samurai` 1.3 under meson has no jobserver client. Under `make -j2` it peaked at 6 workers against a pool of 2. Its
children inherit the root auth, so `UX-1542`'s classifier reads them as the pool's own and cannot report the escape.
Measured in the round-184 `UX-1522` track:

```text
make -j2 -> meson -> samurai 1.3     peak 6   (pool width 2)
```

## Decomposition

surfaces: the `samurai` client in `tools/jobserver/` and the escape classifier of `UX-1542`
guards: a samurai build under the pool peaks at no more than the pool width
gap: no client, and the classifier cannot see the children's auth
track: judgement

## Required Fix

Give samurai a jobserver client, or have the classifier name a child that reads the root auth without a client.

## Out of Scope

Ninja, which has a client; make's own `-j` (`UX-1543`).

## Acceptance Test

A samurai canary under `make -j2` peaks at no more than 2. Mutation: remove the client, and the canary peaks at 6 (red).

## Outcome
