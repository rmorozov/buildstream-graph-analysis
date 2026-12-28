# UX-3540: a cargo told one job in another kind's element is widened by the pool

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-3362`'s design, round 305, 2026-12-24, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-1844; the guard is that row's

## Motivation

`UX-3362` keeps `CARGO_BUILD_JOBS=1` for elements of kind `cargo`. In a `manual`, `make` or `meson` element whose make has a width, the auth in
`MAKEFLAGS` still reaches a cargo told 1, and cargo then reads no width of its own: 7 rustc at once on seven tokens. A `notparallel` element is not
affected, because its other variables say 1 too. It takes a project that sets 1 for cargo alone. A `cargo` element whose name a shared `build-root` hides counts here as well.

An empty `CARGO_MAKEFLAGS` for the whole sandbox is not the answer. rustc reads it before `MAKEFLAGS`, so one that a make starts leaves the pool:

```text
rustc -O -C codegen-units=16, 4 cores, auth in MAKEFLAGS, 2 tokens   threads at once
CARGO_MAKEFLAGS unset                                                4
CARGO_MAKEFLAGS=                                                     16
```

In a `cargo` element `UX-3362` does set it, so a rustc started there by make has this cost today.

## Decomposition

surfaces: the wrapper directory in `tools/jobserver/client/wrappers`, `kind_job_env`
inputs: a cargo told 1 under make, meson and `manual`; a rustc beside it; a sandbox with no wrapper; `--wrapper-dir-mode replace`
journey: a project that keeps cargo serial and lets its makes run wide
gap: one variable speaks to cargo and to rustc
track: judgement

## Required Fix

The auth is hidden from cargo and from nothing else, for example by a `cargo` wrapper that empties the variable for its own cargo where `CARGO_BUILD_JOBS` is 1.

## Out of Scope

A width between 1 and the pool.

## Acceptance Test

In a `manual` element with `MAXJOBS=4` and `CARGO_BUILD_JOBS=1`, a real cargo runs one rustc at a time and a rustc that make starts holds to the
pool. Dropping the wrapper reddens the first, a sandbox-wide variable the second.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-1844`](UX-1844-an-emptied-makeflags-override-hides-the-pools-auth-from-sub-makes.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.
