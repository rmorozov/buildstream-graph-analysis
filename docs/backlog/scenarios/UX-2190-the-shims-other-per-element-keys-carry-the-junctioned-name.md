# UX-2190: the shim's other per-element keys carry the junctioned name

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** UX-2187 Decision (out of row), round 221 | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write (`test_the_shims_per_element_keys_carry_the_junctioned_name.py`)

## Motivation

UX-2187 keyed decision rows by build directory to the full name. Four other keys still use the
shim's short spelling from `--dir`, so two projects that each ship `pkgs/zlib.bst` share them:
the `admission_wait` row (`bwrap_shim.py` `_record_admission_wait`, keyed by `element`), the make
probe cache (`shim_policy._make_probe_cache_path(path, element)`), the shim's kinds lookup
(`bwrap_shim.py:1856`, `kinds.get(element)`, the `kind_mismatch` warning's cause) and the Broker's
plan and proxy FIFOs (`broker.py`, `{element: slack_us}`). Read from code at `557e78b77`, not yet
reproduced: a twin can read its namesake's probe answer, kind, admission wait or slack.

## Decomposition

Input classes: twins in two projects; a nested junction; a shared build directory; no roots from the
show (the flat fallback). Journey: `bga snapshot --jobserver auto` on a junctioned stand-in, the
admission pool, the Broker, the Jobserver table. Each key reuses UX-2187's `build_root_key` table.

## Required Fix

Each of the four keys is the build directory's full name where the show gave roots, with the short
spelling only as UX-2187's fallback; a twin pair reproduces each collision first.

## Out of Scope

The decision rows and held tokens (UX-2187).

## Acceptance Test

On `make-acme.sh`'s three `pkgs/zlib.bst`, each key names three elements, and a twin's probe cache,
kind and admission wait are its own (container).
