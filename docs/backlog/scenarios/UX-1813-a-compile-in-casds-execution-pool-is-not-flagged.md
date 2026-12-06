# UX-1813: a compile that ran in buildbox-casd's execution pool is not flagged, though it escapes the jobserver and Plane 2

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1808` | **Found by:** Ruslan's element-splitting thread, 2026-12-05 ([graph-narrowing.md](../../design/graph-narrowing.md); prototype in /mnt/project-files/element-splitting-2026-12-05/) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

BuildStream starts buildbox-casd with `--buildbox-run --jobs=builders×max-jobs`, a local execution instance behind `remote-apis-socket`. A recc without `RECC_CACHE_ONLY` sends its compiles there: a second parallelism pool no jobserver governs, outside the sandbox tree Plane 2 hooks. recc runs `compiler -M` before its lookup, so an escaped compile looks like a hit in the process tree: a `-M` child and no compiler-proper child. Only recc's own metrics tell them apart.

## Decomposition

Surfaces: the Plane 2 process tree; a capture finding. Input classes: recc with a `-M` and a compiler child (local miss); `-M` only and the metrics say hit; `-M` only and the metrics say miss; recc absent.

## Required Fix

A finding per element: with recc's metrics, the compiles that ran elsewhere are `execute_remote`, the key recc
writes when casd's runner executed the action (readings §3), with `m_only - hits` printed beside it as a
cross-check; with metrics off and `m_only > 0`, an info-level bound ("up to N, hit or escaped; set
RECC_ENABLE_METRICS"), never a count.

## Out of Scope

Configuring recc. Reading casd's own logs.

## Acceptance Test

A `-M`-only invocation whose metrics say hit reads none escaped; `-M`-only with metrics miss and `execute_remote`
reads one; a local miss reads none; metrics off reads the bound, not a count; recc absent, no finding. A mutation
that ignores the metrics (count = `m_only`) reddens the hit case.


## Decision

A finding `recc-compiled-elsewhere` in `bga/findings.py`, reader `capacity-operator`, reading `UX-1808`'s `recc`
block. Rejected: `m_only - hits` as the count (a lost or torn block becomes a false escape); the tree alone as a
count (a hit and an escape have the same tree, readings §2-3).
Files: bga/findings.py
    tests/unit/test_a_compile_in_casds_pool_is_flagged.py
Proof: five fixtures (hit, remote miss, local miss, metrics off, recc absent) and an element with both local and
remote misses. Mutations: count = `m_only` reddens the hit case; reading `execute_local` reddens the remote case; a
count on the metrics-off branch reddens the bound case.
Size: 90
Invariant: none
Inputs: the five classes above plus mixed local and remote misses.
Class: product.
