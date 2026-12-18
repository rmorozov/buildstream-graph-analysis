# UX-1683: a spine cmdline cut at 4095 bytes carries no argv=cut marker

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1573` | **Found by:** round 192 breaker / verifiers, 2026-12-04 | **Serves:** — | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`tools/native_trace/spine.c` reads `/proc/<pid>/cmdline` into `MAX_CMDLINE` (4096) and keeps 4095 bytes with no `argv=cut` marker. A spine-only record for a long compile line is therefore keyed by a truncated command, and the key is wrong. `UX-1573`'s join now prefers the hook's whole argv when both exist, so the defect shows only where the hook has no record of that process.

## Decomposition

Surfaces: the cmdline read and `MAX_CMDLINE` in `tools/native_trace/spine.c`; the `argv_cut` handling in `tools/bst_native_build_tracer.py` (~3779, ~4559). Input classes: a cmdline under 4095 bytes; a cmdline of 4095 bytes or more; a spine-only record; a spine record with a hook partner.

## Required Fix

When the spine cuts a cmdline it marks the record `argv=cut`, as the hook does, so the reader's `argv_cut` handling sees it. A truncated command is not used as a complete invocation key.

## Out of Scope

Raising `MAX_CMDLINE`. The hook's argv.

## Acceptance Test

A spine-only record for a 5 KiB compile line carries the cut marker and is counted under `argv_cut`. A mutation that drops the marker reddens the guard the implementer names here.
