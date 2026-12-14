# UX-1979: a redirect the bind cannot create fails every recc compile

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** brk400 on #400's caught-up head 8766f8d6, 2026-12-07 (findings 2 and 4; /mnt/project-files/steward-breaker-2026-12-04/brk400/REPORT.md) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_recc_hits_and_misses_are_read_per_element.py::test_a_bind_that_cannot_create_the_file_keeps_the_builds_own_path_and_names_the_errno`, `::test_an_opted_in_capture_redirects_into_the_bind_under_the_rows_nonce`, `::test_an_empty_statsd_file_is_no_row_so_the_element_reads_missing_not_zeros`

## Motivation

recc 1.4.7 opens `RECC_METRICS_FILE` at config parse and exits 100 when it cannot ("Cannot open RECC_METRICS_FILE for writing"). brk400 ran it on an inode-full tmpfs (`nr_inodes=3`) with the path the shim injects under `--recc-metrics redirect`: rc 100 and no `a.o`, against rc 0 and `a.o` with the build's own path. A block-full fs instead left a 0-byte file, which published hits 0 and misses 0 beside 3 tree hits (finding 4).

## Decomposition

Surfaces: `tools/native_trace/bwrap_shim.py` (`_probe_redirect`, `record_this_invocation`), `tools/native_trace/recc_cost.py` (`write_sidecar`). Input classes: a bind that refuses the create (ENOENT here, ENOSPC in brk400's case), one that accepts it, and an empty file beside a whole one.

## Required Fix

Probe before injecting. The shim creates `recc-<nonce>.statsd` in the bind (`O_CREAT|O_EXCL|O_NOFOLLOW`) before it injects the path. When the create is refused, the build keeps its own path, the row drops the nonce and records `recc_redirect_refused: <errno>`, and the element reads `not-collected`. An empty statsd file is no sidecar row, so the element reads `missing`, not zeros.

Fall back rather than refuse: the probe is the same create that recc would do, on the same filesystem, one exec earlier. A refused probe costs the metrics half and never the build.

## Out of Scope

A bind that fills between the probe and recc's open: recc appends to a file that already exists, and brk400 measured an existing file on the full fs as still appendable.

## Acceptance Test

`_probe_redirect` into an absent directory returns no file, no nonce and `ENOENT`, and into a writable one creates the file. The real shim under redirect leaves an empty file at the row's nonce. An empty file beside a hit is one row. Each mutation reddens its guard.

## Outcome

Restores: `--recc-metrics redirect` never fails a compile that the build's own path would complete, and an element without counts reads missing, not zero.

| Mutation | Guard |
|---|---|
| `_probe_redirect` returns the plan unprobed | 2 red: `cannot_create`, `opted_in` (no file at the nonce) |
| `if not text: continue` → `if False:` | `empty_statsd` red |

`pytest` over the three recc test files: 665 passed.
