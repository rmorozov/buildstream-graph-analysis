# UX-1565: the escape reader holds every finished process until the log ends

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1542` | **Found by:** Codex on #365 at `6e801915f`, 2026-12-04 ([thread](https://github.com/rmorozov/buildstream-graph-analysis/pull/365#discussion_r4793468558)) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`read_jobserver_escapes` (`tools/native_trace/pool_escapes.py`, the `Fold` around `:234`) keeps every process's
dictionary, command and parent link until the whole log is read. An END only marks a node ended; nothing releases a
finished subtree, even when nothing in it escaped. Codex measured a synthetic trace of 200,000 finished children under
one inherited auth: the reader returned `{}` and added 208,140 KiB to peak RSS. Report assembly calls this reader on
every jobserver capture, so a long build pays a process-count peak the streaming analysis had removed.

## Decomposition

surfaces: `pool_escapes.Fold` (`start`, `end`, `escapes`), `read_jobserver_escapes`
guards: none yet; the Acceptance Test names one
gap: no test bounds the reader's peak memory by live processes rather than all processes
track: judgement (when a finished subtree can be folded to its escape summary)

## Required Fix

A subtree whose root and descendants have all ended is reduced to what `escapes()` needs (its escape rows, or
nothing) and released. Peak memory follows the live process count, not the run's.

## Out of Scope

The saving bound (`UX-1566`); the argv framing (`UX-1554`).

## Acceptance Test

200,000 finished children under one inherited auth: the reader's peak RSS growth stays under a fixed bound (figure set
on the first run and pasted), and 10x the children moves it under 2x. Mutation: keep finished nodes (red).

## Outcome
