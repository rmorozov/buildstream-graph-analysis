# UX-1974: a failed recc sidecar write publishes the previous capture's counters

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the breaker's code pass 2 on round 208 (recc lane), 2026-12-06; scratch b2* under the lane session's scratchpad | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

Reusing one `--invocation-log`, with `<inv>.recc-metrics.jsonl.tmp` pointed at `/dev/full`: `write_sidecar` raises, copy-out suppresses it, the previous capture's sidecar survives, and the new capture publishes `recc_metrics_unattributed.hits = 5` from the old run.

## Decomposition

Surfaces: `tools/native_trace/recc_cost.py` (and its tracer glue). Input classes: the reproduction above; the
UX-1808 fixtures, which must not move.

## Required Fix

Remove the previous sidecar before writing the new one, so a failed write leaves none and the reason reads `missing`.

## Out of Scope

Anything outside the recc fold and its sidecar.

## Acceptance Test

The /dev/full case reads no inherited counter; a mutation keeping the old sidecar reddens it.
