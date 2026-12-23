# UX-2681: a `bst` given by its path leaves the capture's Plane 1 empty

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 251's real builds, 2026-12-23, pre-existing on `25f6d2875` | **Serves:** R1, R4 | **Topic:** ingest | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_bst_given_by_its_path_is_read.py`

## Motivation

`bst_log_to_chrome_trace.py` calls a log a build's when its `Executing command:` line starts with `bst ` or holds ` bst `.
`bga capture run ... -- "$VENV/bin/bst" build` holds neither: `trace.json` has 0 spans, `bga analyze` says
`Total Duration: 0.0s` and nothing names the cause. The tracer itself takes such a command (`is_bst_command`).

## Decomposition

surfaces: `_process_wrapped_line` in `tools/bst_log_to_chrome_trace.py`
inputs: `bst`, `/venv/bin/bst`, `./bst`, `env A=1 /venv/bin/bst`; a path that only holds `bst`; no `bst` at all
gap: the reader's idea of a `bst` command is narrower than the capture's
track: mechanical

## Decision

A word that is `bst`, or a path that ends in `/bst`, makes the command a `bst` one.

## Required Fix

The spans do not depend on how `bst` was spelled.

## Out of Scope

A log written by something other than `run_wrapped`.

## Acceptance Test

The same log under each spelling gives the same spans; one of another command gives none. Mutation: the old test (red).
