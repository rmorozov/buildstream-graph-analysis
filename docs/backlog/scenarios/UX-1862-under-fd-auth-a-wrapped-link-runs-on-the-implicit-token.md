# UX-1862: under the default `fd` auth a wrapped link in a non-`+` recipe runs on the implicit token

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 204 (`UX-1653` bst arm), 2026-12-05 | **Serves:** R5, R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`--jobserver auto` resolves to `fd` auth. GNU make 4.4 closes the pipe for a recipe line without `+` and hands it
`--jobserver-auth=-2,-2`, so the `ld.lld` wrapper (`UX-1512`) reads no pool and pins lld to one thread, and
`--jobserver-lto dtlto` gives the distributor one slot. Measured on the scratch bst project of `UX-1653`
(`thin.bst`, `kind: make`, recipe `ld.lld -shared -o $@ $(OBJS)`, 4 vCPU, BuildStream 2.8.2):

```text
arm                              stderr                                                        link s  busy-in-link
pin   (--jobserver auto)         bga: ld.lld: jobserver unavailable (-2,-2): running on the implicit token  36.1  1.39
dtlto (--jobserver auto --jobserver-lto dtlto)  bga: dtlto: ... running on 1 slot(s)            37.3   1.59
pin   (--jobserver-auth fifo)    -                                                             37.6   2.42
dtlto (--jobserver-auth fifo)    -                                                             15.0   3.16
```

Every ordinary `make` element's final link is a non-`+` recipe, so the default reads DTLTO as no better than the pin.

## Decomposition

surfaces: `bga capture`'s auth resolution (`tools/jobserver/`), the wrapper's `-2,-2` branch in `token.c`
guards: a non-`+` link recipe under make 4.4 with default auth; make 4.2 (fd only); a `+` recipe
track: judgement — prefer `fifo` where the element's make is >= 4.4, or the wrapper reaches the pool another way

## Required Fix

A wrapped link in a non-`+` recipe of a make >= 4.4 element gets the pool under the default auth.

## Out of Scope

make 4.2, which has no fifo (`UX-915`); the wrapper's behaviour when no pool exists.

## Acceptance Test

The scratch project's `dtlto` arm with default auth: no `running on 1 slot(s)` line and the backends' width > 1.
Mutation: force `fd` (red).
