# UX-3361: `replace` mode counts on a ninja wrapper it did not mount

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the breaker's design pass on `UX-3184`, round 295, 2026-12-24, pre-existing | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Low:** `tools/native_trace/bwrap_shim.py` · unrun-mode

**Guard:** `tests/unit/test_replace_mode_hands_no_make_an_auth_it_cannot_read.py`

## Motivation

`kind_job_env` takes a set wrapper directory for a mounted one. Under `replace` only the operator's is mounted, so with no `ninja` in it a
ninja 1.11 is read as `ninja_wrapper`, its `JOBS=-j2` is emptied, and it runs at the host's width: 6 at once where the recipe asked for 2.

## Decomposition

surfaces: `tools/native_trace/bwrap_shim.py` `_ninja_wrappers`
inputs: augment, replace with an operator's `ninja` and without one
gap: a set wrapper directory is read as a mounted one
track: mechanical

## Decision

`Route:` under `replace`, the wrapper directory counts for ninja only when the operator's holds a `ninja`; else a ninja that is no client
is `ninja_static`, and the recipe's `JOBS` stands.
`Files:` `tools/native_trace/bwrap_shim.py`, `tests/unit/test_replace_mode_hands_no_make_an_auth_it_cannot_read.py`
`Mutation:` count on the shipped directory again
`Class:` product
`Invariant:` a tool below the shim runs within the pool or at the width its recipe gave it
`Proof:` the guard's three rows: `replace` without a `ninja`, `replace` with one, `augment`

## Attacks

- Low: the operator's `ninja` holds no tokens. Accepted: the wrapper contract says what it must do.

## Required Fix

The Decision's route.

## Out of Scope

Checking the operator's scripts.

## Acceptance Test

`JOBS=-j4` reaches the recipe under `replace` with ninja 1.11 and no `ninja` in the operator's directory. Counting on the shipped one reddens it.

## Outcome (session, 2026-12-24)

**Premise:** held, with a real bwrap and ninja 1.11 (the breaker's reading above). The guard's cells: `ninja_static` with `JOBS=-j4`
kept, `ninja_wrapper` for the other two.

**Mutation:** the shipped wrapper assumed, 1 failed.

**Deviation:** none.
