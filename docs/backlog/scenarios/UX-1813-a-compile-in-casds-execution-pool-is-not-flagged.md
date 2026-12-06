# UX-1813: a compile that ran in buildbox-casd's execution pool is not flagged, though it escapes the jobserver and Plane 2

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1808` | **Found by:** Ruslan's element-splitting thread, 2026-12-05 ([graph-narrowing.md](../../design/graph-narrowing.md); prototype in /mnt/project-files/element-splitting-2026-12-05/) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_compile_in_casds_pool_is_flagged.py`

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

## Outcome (round 208, 2026-12-06)

**Premise:** held — no finding read a `recc` block; `FINDING_READERS` had no `recc-compiled-elsewhere`.

### The gap, measured

```text
$ python3 -m pytest -n 2 -q tests/unit/test_a_compile_in_casds_pool_is_flagged.py   # bga/findings.py at 6d1467213
E   KeyError: 'recc-compiled-elsewhere'
E   ValueError: not enough values to unpack (expected 1, got 0)   (x5)
========================= 6 failed, 4 passed in 1.05s ==========================
```

The 4 passes are the no-finding cases (hit, local miss, metrics off with no `-M`-only run, recc absent).

### After

```text
$ python3 -m pytest -n 2 -q tests/unit/test_a_compile_in_casds_pool_is_flagged.py tests/unit/test_every_finding_reaches_a_fixture.py \
    tests/unit/test_why_bga_believes_what_it_believes.py tests/unit/test_ci_builds_a_generated_project.py
============================== 59 passed in 6.65s ===============================
```

`_plane2_findings` reads `report['recc']`, keyed by element, beside `compile_cost_by_subtree`: UX-1808's block, whose
report key its Decision does not name. A count is `metrics.execute_remote`, medium, with `m_only - hits` printed beside
it. No metrics and `m_only > 0` is an info bound whose text names `metrics_reason` (`off`, `stderr`, `udp`,
`unattributed`), never a count; counted and bounded elements share one finding and the bound is not added into the
count. Registered: `FINDING_READERS` (capacity-operator), `provenance.py`, the `cli.md` finding row, and
`dev_finding_coverage.UNREACHABLE` (no committed report carries the block) with the set in
`test_ci_builds_a_generated_project.py`.

### Mutations verified red and reverted (3)

| # | mutation | reddened |
|---|---|---|
| M1 | count = `m_only` (`if m_only > 0`) | hit case, local+remote, mixed; 3 failed |
| M2 | read `execute_local` for `execute_remote` | remote miss, local miss, mixed; 3 failed |
| M3 | a count on the metrics-off branch (`counted.append((element, m_only, 0))`) | bound, reason, mixed; 3 failed |
| M4 | count = `m_only - hits` (the rejected route; verifier hold) | torn block, empty metrics; 2 failed |
| M5 | `if metrics:` for `if metrics is not None:` | empty metrics; 1 failed |

Each applied to `bga/findings.py` from a copy and restored from it; after the revert 10 passed.

### Seam with UX-1808

The guard builds `report['recc'] = {element: block}` in UX-1808's Decision shape; the key and level are assumed, not
read from its code. If UX-1808 lands the block elsewhere (a `_plane2_view` row, say), the one read in
`_recc_compiled_elsewhere_finding` moves.
