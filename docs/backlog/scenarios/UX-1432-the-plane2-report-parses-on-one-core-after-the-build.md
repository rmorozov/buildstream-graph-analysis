# UX-1432: the Plane 2 report parses the whole raw log on one core, and only after the build

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** Ruslan, "bga snapshot still takes about 10+ minutes on my project of 3x free desktop-sdk size" (2026-11-29); [the tail audit](../../audits/perf-snapshot-tail-2026-11-29.md) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started

## Motivation

The audit's fixture (3,335 elements, the real fdsdk hook log rescaled,
spine on) reads `load_and_summarize` at 91 s / 807 MB for 1M processes
and 190 s / 1,490 MB for 2M: linear in processes, on one core, after the
build, while the host's other cores idle. The fdsdk libxml2 slice alone
traced 1,082,560 processes, so a project three times fdsdk's size is
near 10M: about 16 minutes and 7 GB by the same line. After `UX-1430`
and `UX-1431` it is 75-80% of the tail. cProfile shares at 1M:
`stream_trace_events` + `_parse_event_head_fast` 26%, the fold's `add`s
34%, `merged`/`_merge_plan` 15%, `parse_open_lines` 6%.

## Decomposition

Input classes: a hook-only log, hook plus spine, opens on and off, gzipped and plain, an interrupted build's truncated last line. Journey: `bga snapshot`'s `Plane 2 report` row.

## Required Fix

Take the parse off the tail's single core. Two shapes, to be decided:

- **During the build.** A reader tails the raw log as the hook writes it
  and builds the packed records (`PackedRecords`, `UX-1242`) as it goes,
  so only the fold and the opens pass remain after the build. It costs
  one core during the build, which the capture must then say it took.
- **Across cores after it.** Byte ranges cut at record boundaries, each
  parsed to packed records in a worker process; pairing keys carry an
  invocation, so a range's unmatched ends are joined at the seams.

Either keeps the report byte-identical (sorted-key sha256) on the
audit's logs.

## Out of Scope

Rewriting the parse in C; the fold's accumulators themselves.

## Acceptance Test

On the audit's 2M-process log, the tail's `Plane 2 report` row reads
under half of 190 s on a four-core host, with the report's sorted-key
sha256 unchanged.
