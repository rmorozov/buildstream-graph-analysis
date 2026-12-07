# UX-1430: the raw log's gzip waits for the Plane 2 report, and the report for nothing

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** Ruslan, "bga snapshot still takes about 10+ minutes on my project of 3x free desktop-sdk size" (2026-11-29); [the tail audit](../../audits/perf-snapshot-tail-2026-11-29.md) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** test_the_raw_log_compresses_beside_the_report.py

## Motivation

`take_snapshot` gzips the raw log only after the tracer returns, so the
tail pays the report and the compression in series: 91.3 s and then
20.6 s at 1M processes, 17% of the tail. The two jobs read the same file,
and zlib and file reads release the GIL.

## Decomposition

Input classes: a raw log present at the first after-build phase; absent (no build ran); a thread that fails; a capture that raises. Journey: `bga snapshot -- bst build`, its `raw log gzip` row in `tail.json`.

## Required Fix

Start the compression on a thread when the first after-build phase
opens (`progress.set_on_after_phase`). Write it to `plane2.log.gz.partial`
and publish it only after the tracer returns, because the report and the
run-directory phase still read the plain log. A failed thread falls back
to `_compress_raw_log`, and an interrupted capture leaves no partial.

## Out of Scope

The compression level (`UX-1075`); the report's own cost (`UX-1432`).

## Acceptance Test

`test_the_raw_log_compresses_beside_the_report.py`: compression is
under way while a `Plane 2 report` phase is open, the plain log is
still whole after the thread ends, and the `.gz` is published only
afterwards, level 6, its header naming `plane2.log`. A failed thread
falls back, and a before-build phase starts nothing.

## Outcome (round 177, 2026-11-29) — 🟢 Done

**Gap measured.** `de60350c`, 3,335 elements, 1M processes, spine on
(the audit's `step.py`): `report` 91.3 s, then `gzip` 20.6 s.

**Close measured.** Same log, the round's tree, one process: report
99.8 s with the gzip wait after it 0.9 s, and 23.1 s / 0.0 s at 248,545
processes. The report alone on that log reads 23.0-24.0 s, so the
thread costs it nothing measurable. `zcat plane2.log.gz | cmp - p250k.log`
is identical.

| mutation | reddened |
|---|---|
| the phase hook never fires | began, 1 failed |
| it fires for a before-build phase too | 1 failed |
| the thread publishes the `.gz` itself | unpublished, 1 failed |
| the header loses `filename` | 1 failed |
| a failed thread leaves its partial | 1 failed |
| no fallback after a failed thread | 1 failed |
| the old success rule (`OSError` only, no flag) | the `MemoryError` clause, 1 failed |
| `abandon` neither cancels nor joins | the interrupt clause, 1 failed |
| no cleanup around the final wait | the final-wait clause, 1 failed |
| the gzip starts at any after-build phase | the ready-signal and placeholder clauses, 2 failed |

**Deviation.** None.

**Review (#355, 2026-11-29).** Two holes, fixed: a non-`OSError` mid-copy
closed a valid gzip of a prefix and published it, so only a copy that
reached its end sets `done`; and `abandon` unlinked a partial the thread
had not opened yet, so it now cancels at the next chunk and joins first.

**Second review (#355).** An interrupt during `finish`'s wait left the
partial: the tail now abandons on any exception there too.

**Third review (#355).** With `UX-1434` the first after-build phase is
the copy-out, so the thread could gzip the tracer's empty placeholder
and publish it over the moved log (30/30 in the review). The gzip now
starts on `progress.raw_log_ready()`, which `copy_out` calls after
`move_out` returns; no phase starts it.
