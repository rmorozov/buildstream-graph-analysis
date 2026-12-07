# UX-1988: a bind that fills after the redirect probe publishes partial recc counts as counts

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** brk400b on #400 at 0b57f2dd, 2026-12-07 (/mnt/project-files/steward-breaker-2026-12-04/brk400b/REPORT.md) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

brk400b finding 4 (q2.py): on a 64 KiB tmpfs, the probe made, then the fs filled to 1 free page, 30 real recc cache hits all exited 0 with a.o (the build holds). The file stopped at 4096 bytes and the sidecar read hits 21 and unparsed 1, flagged only by the tree-and-metrics disagreement reason. With 0 free pages the file stays 0 bytes and reads missing, correctly. UX-1979 put this out of scope: it is recc's own append.

## Decomposition

Surfaces: `tools/native_trace/recc_cost.py` (`_block`, the reason); the sidecar row. Input classes: a file cut at a page boundary mid-run; a whole file.

## Required Fix

A metrics file whose invocation blocks fall short of the tree's invocations reads as `partial`, not as counts, with the measured blocks beside it.

## Out of Scope

Anything outside the recc redirect and its sidecar.

## Acceptance Test

Thirty tree invocations against 21 counted blocks read `partial` with no hit rate, and a mutation publishing the counts reddens it.
