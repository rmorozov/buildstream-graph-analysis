# UX-1980: a failed recc sidecar write leaves a torn `.tmp` in the run dir

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** brk400 on #400's caught-up head 8766f8d6, 2026-12-07 (/mnt/project-files/steward-breaker-2026-12-04/brk400/REPORT.md) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_recc_counter_lands_on_its_own_sandbox.py`

**Invariant:** a failed sidecar write leaves no file.

## Motivation

brk400 finding 3 (p6.py): 200 statsd files under RLIMIT_FSIZE 4096 with SIGXFSZ ignored. `_copy_invocation_log` returned and left `inv.jsonl.recc-metrics.jsonl.tmp`, 4096 bytes, ending in a cut row. Separate from UX-1974, where the previous sidecar survives.

## Decision

```text
Route:     `.tmp` is unlinked on any exception, an interrupt included, which is then raised again. With UX-1974.
```

## Decomposition

Surfaces: `tools/native_trace/recc_cost.py`. Input classes: a write that fails partway (EFBIG, ENOSPC); a whole write, which must not move.

## Attacks

- Low: a SIGKILL inside the write leaves `.tmp`. Accepted: nothing reads it, and the next write replaces it.

## Required Fix

Unlink the `.tmp` when the write or the replace raises, then re-raise.

## Out of Scope

Anything outside the recc fold and its sidecar.

## Acceptance Test

With `open` patched to fail after N bytes, no `.tmp` remains, and a mutation dropping the unlink reddens it.

## Outcome (session, 2026-12-23)

**Premise:** held.

### After

No `.tmp` is left by a failed write.

### Mutations verified red and reverted (2)

| # | mutation | reddened |
|---|---|---|
| M1 | tmp kept | `test_a_failed_sidecar_write_leaves_neither_the_last_captures_counters_nor_a_tmp` and 1 more |
| M2 | an interrupt keeps the tmp | `test_an_interrupt_in_the_sidecars_rename_leaves_no_tmp` |

### Deviation from the Required Fix

None.
