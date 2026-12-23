# UX-1974: a failed recc sidecar write publishes the previous capture's counters

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the breaker's code pass 2 on round 208 (recc lane), 2026-12-06; scratch b2* under the lane session's scratchpad | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_recc_counter_lands_on_its_own_sandbox.py`

**Invariant:** a sidecar beside an invocation log is that capture's own.

## Motivation

Reusing one `--invocation-log`, with `<inv>.recc-metrics.jsonl.tmp` pointed at `/dev/full`: `write_sidecar` raises, copy-out suppresses it, the previous capture's sidecar survives, and the new capture publishes `recc_metrics_unattributed.hits = 5` from the old run.

## Decision

```text
Route:     The copy-out removes the old sidecar before it copies the invocation log or parses a file, so an error in
           either leaves none. `write_sidecar` then writes `.tmp` and renames it. `UX-1808`'s test that a failed write keeps
           the last whole sidecar asserted the defect and is turned round.
Rejected:  A capture id inside the sidecar: another key to check at every reader.
Proof:     one unlink.
```

## Decomposition

Surfaces: `tools/native_trace/recc_cost.py` (and its tracer glue). Input classes: the reproduction above; the
UX-1808 fixtures, which must not move.

## Attacks

- Medium: a directory that lets no name go keeps the old sidecar and ended the copy-out. Fixed: it is emptied instead, and the
  error costs the metrics half alone.

## Required Fix

Remove the previous sidecar before writing the new one, so a failed write leaves none and the reason reads `missing`.

## Out of Scope

Anything outside the recc fold and its sidecar.

## Acceptance Test

The /dev/full case reads no inherited counter; a mutation keeping the old sidecar reddens it.

## Outcome (session, 2026-12-23)

**Premise:** held: `UX-1808`'s own test kept the old sidecar through a failed write.

### After

Neither a failed write nor a failed copy leaves the last capture's counts; the block reads `missing`.

### Mutations verified red and reverted (3)

| # | mutation | reddened |
|---|---|---|
| M1 | old sidecar kept | `test_a_stale_sidecar_is_removed_when_a_capture_wrote_no_statsd` and 1 more |
| M2 | not before the copy | `test_a_copy_that_raises_leaves_no_sidecar_of_the_last_capture` |
| M3 | not emptied where unlink is refused | `test_a_sidecar_the_directory_will_not_let_go_is_emptied` |

### Deviation from the Required Fix

None.
