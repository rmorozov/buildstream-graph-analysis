# UX-1884: the harness regrows requests.jsonl with fillers only, never a real request row past the reader's offset

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** `UX-1644` | **Found by:** the round-205 breaker on 108da316c (read, not reproduced) | **Serves:** R5 | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`Harness.file_fault(..., "regrow")` appends `{"event": "regrown"}` fillers past every reader's offset. On the ledger
and decisions files no reader acts on a filler, which is the point. On `requests.jsonl` a truncate followed by a
shim's real `start`/`withdraw` rows growing the file past the admission broker's old offset is the case that matters
(`UX-1645`'s), and the walk models it only when a world step happens to append between the truncate and the read.

## Decomposition

surfaces: `tests/jobserver_harness.py` (`file_fault`'s regrow)
guards: the reach test counts a regrow of requests that carries a real row
gap: a regrow carries no row a reader must act on
track: bounded

## Required Fix

On `requests.jsonl`, regrow with a real pending sandbox's `start` row when one is waiting, else fillers.

## Out of Scope

The admission broker's reader.

## Acceptance Test

The reach test's `regrow requests (row)` count is above 0 over the tier's seeds; dropping the real row reds it.

## Outcome (round 248, 2026-12-23)

Closed by `UX-2611`: `requests.jsonl` had one writer, the admission shim, and one reader, the `AdmissionBroker`. Both are
deleted and the harness has no such file, so there is no row a regrow could carry.

No mutation of its own: the code is deleted, and `UX-2611` holds the refusal's table.
