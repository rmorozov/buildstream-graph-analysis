# UX-1988: a bind that fills after the redirect probe publishes partial recc counts as counts

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** brk400b on #400 at 0b57f2dd, 2026-12-07 (/mnt/project-files/steward-breaker-2026-12-04/brk400b/REPORT.md) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_recc_counter_lands_on_its_own_sandbox.py`

**Invariant:** counts are published only when every compile the tree saw wrote its block.

## Motivation

brk400b finding 4 (q2.py): on a 64 KiB tmpfs, the probe made, then the fs filled to 1 free page, 30 real recc cache hits all exited 0 with a.o (the build holds). The file stopped at 4096 bytes and the sidecar read hits 21 and unparsed 1, flagged only by the tree-and-metrics disagreement reason. With 0 free pages the file stays 0 bytes and reads missing, correctly. UX-1979 put this out of scope: it is recc's own append.

## Decision

```text
Route:     recc writes exactly one `recc.input_size_bytes` or `recc.unsupported_command` line for each command it ran: a hit,
           a miss, a failed compile, a missing header, a link, `-E`, `--version`, `-MM`, stdin, assembly, a skipped cache (18
           shapes read on 1.4.7). `blocks` counts them in the sidecar row. The tree's side is the reccs that ended on their
           own and ran a child, a recc that runs a recc included. A sandbox with fewer blocks than that makes its element
           `metrics: null`, `metrics_reason: partial`, with the counts under `metrics_partial` beside `blocks` and
           `invocations`. Two hits or misses and no block at all is a recc that writes neither name: not judged, and
           neither is a sidecar older than this row.
Rejected:  Counting hits and misses: a configure probe whose header is missing writes neither, and would void the element's rate.
           Comparing per element: one sandbox's surplus then covers the other's loss.
Proof:     A recc a signal ended is owed no block, so a cancelled build is not partial for it.
```

## Decomposition

Surfaces: `tools/native_trace/recc_cost.py` (`_block`, the reason); the sidecar row. Input classes: a file cut at a page boundary mid-run; a whole file.

## Attacks

- Medium: a file cut inside its first block holds a hit and no block, and read as whole. Fixed: one lone counter is judged.
- Medium: `recc recc gcc` writes two blocks and owed one. Fixed: each recc owes its own; a shell script named recc owes none.
- Medium: an element whose reccs only link had no row, so it read `missing`. Fixed: a block line keeps the row.
- Residual: where the trace lies on the disk that filled, it loses the reccs with their blocks, and the capture's own cut-trace
  notice is the signal.
- Medium (code): `bash -c 'mkdir -p o; recc nosuchcc'` execs the recc, so `mkdir` was its child and a block was due that recc never
  writes; with six hits behind such a shell `m_only` read 0 and `compile_runs` 6. Fixed: a recc starts at its own exec, which the
  trace always held (`exec_ts`), and what ran before it is outside CPU. A first fix by the command's name hid lost blocks.
- Medium (code): a file over the 16 MiB read bound was called cut by a full disk. Fixed: it reads its counts and the disagreement.
- Low (code): a recc that writes neither line reads `partial` for one compile alone. Accepted: 1.4.7 writes one each time.

## Required Fix

A metrics file whose invocation blocks fall short of the tree's invocations reads as `partial`, not as counts, with the measured blocks beside it.

## Out of Scope

Anything outside the recc redirect and its sidecar.

## Acceptance Test

Thirty tree invocations against 21 counted blocks read `partial` with no hit rate, and a mutation publishing the counts reddens it.
