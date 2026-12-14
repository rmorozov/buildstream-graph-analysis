# UX-1980: a failed recc sidecar write leaves a torn `.tmp` in the run dir

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** brk400 on #400's caught-up head 8766f8d6, 2026-12-07 (/mnt/project-files/steward-breaker-2026-12-04/brk400/REPORT.md) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

brk400 finding 3 (p6.py): 200 statsd files under RLIMIT_FSIZE 4096 with SIGXFSZ ignored. `_copy_invocation_log` returned and left `inv.jsonl.recc-metrics.jsonl.tmp`, 4096 bytes, ending in a cut row. Separate from UX-1974, where the previous sidecar survives.

## Decomposition

Surfaces: `tools/native_trace/recc_cost.py`. Input classes: a write that fails partway (EFBIG, ENOSPC); a whole write, which must not move.

## Required Fix

Unlink the `.tmp` when the write or the replace raises, then re-raise.

## Out of Scope

Anything outside the recc fold and its sidecar.

## Acceptance Test

With `open` patched to fail after N bytes, no `.tmp` remains, and a mutation dropping the unlink reddens it.
