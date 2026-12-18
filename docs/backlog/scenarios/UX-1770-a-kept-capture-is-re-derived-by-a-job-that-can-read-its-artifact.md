# UX-1770: a kept capture is re-derived by a job that can read its artifact

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-1681 | **Found by:** round 201, closing UX-1681 (2026-12-05) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`UX-1681` keeps the whole raw log and the CPU samples in the run's `fdsdk-capture` artifact for 14 days, but a session
cannot read it: `curl .../actions/artifacts/15787882375/zip` fails `CONNECT tunnel failed, response 403` here. So the
re-derive that saves a re-capture (about 6 runner-hours per tracer-side row) still needs a person to download 137 MB.

## Decomposition

Surfaces: a `workflow_dispatch` job taking a capture run id; the capture branch it publishes to. Input classes: artifact
present; expired; a run with no `element-cpu-samples.jsonl` (before `UX-1681`).

## Required Fix

A dispatchable job downloads the named run's artifact, runs the re-derive command its `capture-context.txt` names on the
head it was dispatched from, merges the run-only keys from the published `native-report.json`, and pushes the result to a
`captures/rederived/<run>-<sha>` ref a session can fetch. An expired artifact or a missing samples file fails with that
reason.

## Out of Scope

Re-running `bga analyze` on the re-derived report; keeping the raw log in git.

## Acceptance Test

Dispatched on the 615ab47f cold run with an unchanged tracer, the re-derived report equals the published one; the run
time and artifact size are pasted.
