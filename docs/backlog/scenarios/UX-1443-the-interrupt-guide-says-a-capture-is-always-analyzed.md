# UX-1443: the interrupt guide says whatever the build completed is analyzed; an interrupt in the raw log's copy-out analyzes nothing

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** review 41 (2026-11-30) | **Serves:** R5 | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

`docs/guides/real-project.md:91`: "`bga snapshot` exits **130**. Whatever the
build completed is kept and analyzed", and `:99`: an interrupt during the
post-build extraction "is the one case with a next step". `UX-1434` added a
second. A Ctrl-C while `publish_raw_log` moves the log, or a write that fails
there, raises `PublishInterrupted` or `RawLogRefused`; `main` prints
"Interrupted, and no Plane 2 trace can be analyzed: ..." and returns 130
without parsing (`tools/bst_native_build_tracer.py:11254-11256`). The
complete trace stays in the capture's private scratch, `0600`, and the notice
names its path. The guard `test_the_raw_log_is_moved_out_of_the_scratch.py`
holds the behaviour; no guide says it, or what to run next.

## Required Fix

`real-project.md`'s interrupt section names the case, the line the notice
prints, and the next step, checked by running `bga capture report TRACE` on a
kept trace (cli.md:1357) rather than assumed.

## Out of Scope

Changing the refusal or where the trace is kept.

## Acceptance Test

A guard reads the notice's lead words from the tracer's source and finds them
in `real-project.md`; a reworded notice reddens it.
