# UX-3066: a plain `make` that a recipe interrupts keeps the pool tokens it held

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's attack on PRs 483 and 485, 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3761; the guard is that row's

## Motivation

A make with no `-jN` joins the pool as a client of its own, and GNU make 4.4.1 does not give its tokens back when a signal ends it.
A recipe that carries on (`timeout 60 make || make`) then has fewer for the next one, until the sandbox ends. On a pool of 3, with
four 2 s jobs up when TERM lands:

```text
make                          0 of 3 left
make -j4                      3 of 3        through the relay
jobserver_pool.py -j4 make    3 of 3        UX-3061 gives the make its width, so it relays
jobserver_pool.py make        0 of 3        no width in the call, none in JOBS
```

Since `UX-2758` (round 281) `jsgate.so` gives them back for every signal make catches; on a pool of 3 the first and the
fourth line read 3 of 3 with make 4.2.1, 4.3 and 4.4.1. Left:

- A signal make does not catch: `KILL`, `PIPE` (`make loud | head -c 10` leaves 2 of 3), and `USR2`, `ALRM`, `ABRT` and `VTALRM`
  (12 of 12 runs each, the steward's `sig.py other`, 2026-12-23).
- A signal between make's read of a token and `jsgate.so`'s count of it loses that one token. It needs no forcing: one INT or TERM at a
  random time in `make churn` (600 `/bin/true` jobs, the steward's `race.py`, 2026-12-23) lost it in 2 of 2,374 runs on make 4.3, where
  main loses at the same rate, and in 2 of 1,341 on 4.4.1, where main lost tokens in 214 of 274.
- A make `jsgate.so` is not loaded in.

## Decomposition

surfaces: `bga_run_make` in `tools/jobserver/client/wrappers/_common.sh`, `tools/jobserver/client/token.c`
inputs: KILL, PIPE, USR2, ALRM, ABRT or VTALRM of a make, a caught signal between a read and its count, or any signal to one without `jsgate.so`, with no `-jN`, a bare `-j`, `cmake --build` on Makefiles
journey: a recipe that bounds its build with `timeout` and retries
gap: tokens held by a dead client
track: judgement

## Required Fix

The tokens of a make that a signal ends go back to the pool while its sandbox lives, by a relay with no ceiling or by a holder that
outlives it.

## Out of Scope

A sandbox that ends: the audit pays its tokens back.

## Acceptance Test

Each of the four lines above reads 3 of 3 with `timeout -s KILL` and `-s USR2`, and with `LD_PRELOAD` reset.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3761`](UX-3761-a-token-waits-for-nobody-or-a-tick-grows-with-the-build-and-the-pool-runs-below-its-size.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.
