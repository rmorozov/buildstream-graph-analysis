# UX-1399: Plane 2 attributes elements that build at the same time

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 3 on fdsdk, 2026-11-28 (Ruslan's thread) | **Serves:** R2, R1 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

fdsdk sets `build-root: /buildstream-build`. On `783dba2b-cold-b4j4-45353008659`, 62.4% of processes are attributed; 42 of 42
unattributed elements over 1 min overlapped another, 6 of 6 that ran alone were attributed. At `--builders 1`
(`783dba2b-incremental-b1j4-46138924901`) attribution is 100%. openssl and icu, the elements whose contention UX-1397 measures, are
invisible exactly when they matter.

## Decomposition

Input classes: build-root override with overlapping sandboxes; with serial sandboxes; no override. Surfaces:
`tools/native_trace/bwrap_shim.py`, `tools/bst_native_build_tracer.py` (`resolve_junction_names`, the UX-56 correlation). The
shim sees each sandbox's argv; the key that survives the override is the judgement.

## Required Fix

Attribute each sandbox to its element by a per-sandbox key that a build-root override does not collapse, falling back to timing only
when the key is absent; the coverage line names how many sandboxes each mechanism resolved.

## Out of Scope

Junction naming (UX-1320's); spine coverage.

## Acceptance Test

A tracer unit fixture of two overlapping sandboxes under one build-root resolves both to their elements; a mutation removing the
per-sandbox key reddens it. Field reading: a cold fdsdk capture dispatched from the branch reads attribution ≥ 95%.

## Decision

```text
Route:     the shim writes `commands_digest` (sha256 of the sandbox command's stripped, non-blank lines, from argv before
           rewrite) into each invocations.jsonl row; the tracer computes the same digest from each element's BuildStream
           build log (path from Plane 1's BUILD START line) and resolves by digest, timing (UX-56) only to break ties or
           when the digest is absent; the coverage line counts sandboxes per mechanism
Rejected:  cas-tmpdir staging dir - unique but Plane 1 never names it; --setenv/--chdir/PWD - the collapsed build root
           (95 of 107 dir_tag `buildstream-build`); "Running commands" sub-spans - 5 of 32 at builders 4; Plane 1 main-log
           command detail - cut at 20 lines, 10 of 32 unique; hook `cmd=` - capped at 4096 B; patching bst - invasive
Files:     tools/native_trace/bwrap_shim.py; tools/bst_native_build_tracer.py (`element_command_digests`, key-first
           `correlate_invocations`, coverage line, `--element-logs DIR` for offline report);
           tests/unit/test_overlapping_sandboxes_resolve_by_their_commands.py; this file's Outcome
Guard:     that file: two sandboxes, same dir_tag, ends inside both BUILD spans, resolve to their elements
           (`by_commands: 2`); the shim's digest of a batched argv equals the tracer's digest of the log block
Mutation:  ignore `commands_digest` in `correlate_invocations` (both ambiguous); drop `.strip()` on one side
Class:     product
Split:     one track, ~150 lines; opus past 150 (UX-1039)
Question:  none
Evidence:  offline, the 32 recorded argvs of 783dba2b-cold resolve 32/32 by digest (7 timing-resolved agree); without
           fdsdk's ELEMENT_NAME lines 23/32; timing alone 5/32. The >=95% field reading needs a fresh cold capture.
```

## Outcome
