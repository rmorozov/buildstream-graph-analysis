# UX-3362: a `notparallel` cargo element is widened by the pool

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-3064`'s design, round 295, 2026-12-24, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

A `notparallel` element is pinned and joins nothing (`UX-842`). The shim reads the pin off `MAKEFLAGS`, `JOBS` and `MAXJOBS`, and a cargo
element shows it as `CARGO_BUILD_JOBS=1`, which `kind_job_env` unsets beside the auth. Leaving it set would not help: cargo reads no
width of its own once it has a jobserver. cargo 1.97.0, eight independent crates, `CARGO_MAKEFLAGS` with seven tokens:

```text
CARGO_BUILD_JOBS   unset  1  2  4
rustc at once      8      8  8  8
```

`UX-3064` reads the 1 for `pyproject` alone.

## Decomposition

surfaces: `parse_element_max_jobs` and `recipe_promise` in `tools/jobserver/shim_policy.py`
inputs: `CARGO_BUILD_JOBS` as 1, 4, absent; kinds cargo, make beside it, one a shared root hides
journey: a crate whose build script cannot run beside another
gap: the pin rule reads three variables and cargo has a fourth
track: judgement

## Required Fix

`CARGO_BUILD_JOBS=1` pins an element whose kind is `cargo`, and its decision row reads `pinned`. Decide whether it pins the other kinds too: a
project that sets it for every element gives a `notparallel` make element both.

## Out of Scope

A width between 1 and the pool.

## Acceptance Test

A cargo element with `CARGO_BUILD_JOBS=1` is handed no auth, and its real cargo runs one rustc at a time; with 4 it holds to the pool.
Dropping the variable from the pin rule reddens it.
