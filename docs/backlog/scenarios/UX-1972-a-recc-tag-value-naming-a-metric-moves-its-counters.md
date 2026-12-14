# UX-1972: a tag value that names a recc metric moves its counters

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the breaker's code pass 2 on round 208 (recc lane), 2026-12-06; scratch b2* under the lane session's scratchpad; Codex on #400 (comment 4821880597), 2026-12-07 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

With real recc 1.4.7 and `RECC_METRICS_TAG_job=recc.action_cache_miss`, `parse_statsd` read misses 469, execute_local 0, compiler_deps_ms 0 and 11 unparsed lines against the truth of 1, 1 and 10: the resync takes the rightmost known `recc.` inside the tag value. `host=recc.execute_ci` and `x=a|b` lose the hit (hits 0, 7 unparsed).

## Decomposition

Surfaces: `tools/native_trace/recc_cost.py` (and its tracer glue). Input classes: the reproduction above; the
UX-1808 fixtures, which must not move.

## Required Fix

Resync only where a metric name can start (line start or the end of the previous `|type`), never inside a `,tag=value` run; a value is the text after the last `:` before `|`.

## Out of Scope

Anything outside the recc fold and its sidecar.

## Acceptance Test

Real recc output with the three tags reads hits, misses and execute_local as without tags; a mutation resyncing on any `recc.` reddens it.
