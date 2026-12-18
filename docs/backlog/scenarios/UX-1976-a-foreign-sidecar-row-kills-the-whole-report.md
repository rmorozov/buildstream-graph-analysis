# UX-1976: a foreign row in the recc sidecar loses the whole Plane 2 report

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the breaker's code pass 2 on round 208 (recc lane), 2026-12-06; scratch b2* under the lane session's scratchpad | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

Beside a live cold capture, one sidecar row `{"nonce":"x-1","hits":"7"}` makes `load_and_summarize` die with `TypeError: unsupported operand type(s) for +: 'int' and 'str'`; `{"nonce":["x"]}` dies unhashable; `hits: 1e400` publishes `inf`. `read_sidecar` says a foreign line is skipped.

## Decomposition

Surfaces: `tools/native_trace/recc_cost.py` (and its tracer glue). Input classes: the reproduction above; the
UX-1808 fixtures, which must not move.

## Required Fix

Validate each sidecar row's types (str nonce, finite non-negative int counters) and skip the rest into an unparsed count.

## Out of Scope

Anything outside the recc fold and its sidecar.

## Acceptance Test

The three rows leave the report whole with the foreign rows counted; a mutation skipping the validation reddens it.
