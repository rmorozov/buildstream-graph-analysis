# UX-1987: a symlink at one sandbox's recc nonce path moves its counters into another element's row

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** brk400b on #400 at 0b57f2dd, 2026-12-07 (/mnt/project-files/steward-breaker-2026-12-04/brk400b/REPORT.md) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

brk400b finding 3 (q3.py): with recc-1-1.statsd replaced by a symlink to recc-2-2.statsd, real recc run with A's path wrote A's count into row 2-2, and row 1-1 vanished. On base, with the link planted before recc created the file, row 2-2 held 2 counts. recc follows the link: O_NOFOLLOW covers the shim's probe and the tracer's read, never recc's own open, and the bind is writable from every sandbox. Pre-existing. Only a hostile sandbox can do it.

## Decomposition

Surfaces: `tools/native_trace/bwrap_shim.py` (where the redirected file lives); `recc_cost.write_sidecar`. Input classes: a link swapped in before and after recc's first open; a well-behaved pair of sandboxes.

## Required Fix

Give each sandbox a metrics file no other sandbox can reach: a per-sandbox subdirectory bound only into its own sandbox, or a bind of the single file. Settle which in a Decision, because it changes the shim's bind arguments.

## Out of Scope

Anything outside the recc redirect and its sidecar.

## Acceptance Test

A sandbox that swaps a link at another sandbox's nonce path cannot move that sandbox's counts, read against real recc as in q3.py, and a mutation back to the shared bind reddens it.
