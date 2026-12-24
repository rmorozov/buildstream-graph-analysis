# UX-1987: a symlink at one sandbox's recc nonce path moves its counters into another element's row

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** brk400b on #400 at 0b57f2dd, 2026-12-07 (/mnt/project-files/steward-breaker-2026-12-04/brk400b/REPORT.md) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_recc_counter_lands_on_its_own_sandbox.py`

**Invariant:** a sandbox's metrics file is written by that sandbox alone.

## Motivation

brk400b finding 3 (q3.py): with recc-1-1.statsd replaced by a symlink to recc-2-2.statsd, real recc run with A's path wrote A's count into row 2-2, and row 1-1 vanished. On base, with the link planted before recc created the file, row 2-2 held 2 counts. recc follows the link: O_NOFOLLOW covers the shim's probe and the tracer's read, never recc's own open, and the bind is writable from every sandbox. Pre-existing. Only a hostile sandbox can do it.

## Decision

```text
Route:     A directory of its own for each sandbox. The tracer makes `recc/` beside `bind/` in its scratch, never bound; the
           shim makes `recc/<nonce>/recc.statsd` there and injects `--bind <that directory> <bind_dst>-recc` with
           `RECC_METRICS_FILE` naming the file in it. The copy-out reads `recc/` and no longer looks in the bind.
Rejected:  A bind of the single file: a mount point can be neither removed nor renamed, so a recipe that does `rm -f`, `mv` or
           `sed -i` on its own metrics file fails under the capture (EBUSY, bwrap 0.9.0).
Proof:     A link the sandbox leaves in its directory resolves, for the copy-out, to a file it opens with O_NOFOLLOW: that
           sandbox's counts are lost and no other's move. One more mount, and none without `redirect`.
```

## Decomposition

Surfaces: `tools/native_trace/bwrap_shim.py` (where the redirected file lives); `recc_cost.write_sidecar`. Input classes: a link swapped in before and after recc's first open; a well-behaved pair of sandboxes.

## Attacks

- High: the single-file bind of the first design failed `rm -f "$RECC_METRICS_FILE"` under `set -e`, so the capture broke a build
  that passes without it. Fixed: the directory.
- Low (code): `rm -rf` of the file's whole directory and a hard link out of it fail under `redirect` (EBUSY, EXDEV). Accepted: the
  old bind failed them the same way, and `redirect` is opt-in.
- Low (code): a sandbox that writes another's nonce on its own row takes that file. Accepted, as before; the reason says the tree
  disagrees.

## Required Fix

Give each sandbox a metrics file no other sandbox can reach: a per-sandbox subdirectory bound only into its own sandbox, or a bind of the single file. Settle which in a Decision, because it changes the shim's bind arguments.

## Out of Scope

Anything outside the recc redirect and its sidecar.

## Acceptance Test

A sandbox that swaps a link at another sandbox's nonce path cannot move that sandbox's counts, read against real recc as in q3.py, and a mutation back to the shared bind reddens it.

## Outcome (session, 2026-12-23)

**Premise:** held.

### After

Under real bwrap a sandbox sees no other's directory, its link at the other's file moves nothing, and `mv`, `sed -i` and `rm` on its
own file pass.

### Mutations verified red and reverted (4)

| # | mutation | reddened |
|---|---|---|
| M1 | one directory for all | `test_an_opted_in_capture_binds_the_sandboxs_own_file_under_the_rows_nonce` and 2 more |
| M2 | the file itself bound | `test_an_opted_in_capture_binds_the_sandboxs_own_file_under_the_rows_nonce` and 2 more |
| M3 | copied out of the bind | `test_the_capture_reads_the_directory_it_told_the_shim_and_that_is_outside_the_bind` |
| M4 | made in the bind | `test_the_capture_reads_the_directory_it_told_the_shim_and_that_is_outside_the_bind` |

### Deviation from the Required Fix

None.
