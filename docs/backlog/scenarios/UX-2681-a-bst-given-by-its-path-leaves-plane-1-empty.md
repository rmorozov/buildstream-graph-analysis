# UX-2681: a `bst` given by its path leaves the capture's Plane 1 empty

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 251's real builds, 2026-12-23, pre-existing on `25f6d2875` | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_bst_given_by_its_path_is_read.py`

## Motivation

`bst_log_to_chrome_trace.py` calls a log a build's when its `Executing command:` line starts with `bst ` or holds ` bst `.
`bga capture run ... -- "$VENV/bin/bst" build` holds neither: `trace.json` has 0 spans, `bga analyze` says
`Total Duration: 0.0s` and nothing names the cause. The tracer itself takes such a command (`is_bst_command`).

## Decomposition

surfaces: `_process_wrapped_line` in `tools/bst_log_to_chrome_trace.py`
inputs: `bst`, `/venv/bin/bst`, `./bst`, `env A=1 bst`; a path that only holds `bst`; `install x /opt/bin/bst`; no `bst` at all
gap: the reader's idea of a `bst` command is narrower than the capture's
track: mechanical

## Decision

A first word that ends in `/bst` makes the command a `bst` one, beside main's rule. Rejected: any such word, which makes
one of `install x /opt/bin/bst`.

## Required Fix

The spans do not depend on how `bst` was spelled.

## Out of Scope

A log written by something other than `run_wrapped`.

## Acceptance Test

The same log under each spelling gives the same spans; one of another command gives none. Mutation: the old test (red).

## Outcome (round 251, 2026-12-23) — 🟢 Done

**Premise:** held, on the released reader too.

### The gap and the close, measured

BuildStream 2.8.2, `m040.bst` of a 300-element project, `bga capture run --run-dir`, then `bga analyze`:

```text
25f6d2875, -- /venv/bin/bst build    0 spans   Total Duration: 0.0s
25f6d2875, -- bst build              4 spans   Total Duration: 17.3s
one cut log of 300 elements          the path 0 spans, the same log with `bst` 105; here 105 both ways
```

### Mutations verified red and reverted

Three over a green baseline: the old test, any word that ends in `/bst`, the bare word dropped. Each reddens
`test_a_bst_given_by_its_path_is_read.py`.

### Deviation from the Required Fix

None.
