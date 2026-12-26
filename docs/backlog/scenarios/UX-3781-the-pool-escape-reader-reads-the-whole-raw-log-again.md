# UX-3781: the pool-escape reader reads the whole raw log again, on one core

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-1438`'s closing reading, round 326 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

With `--jobserver`, `report_escapes` calls `read_jobserver_escapes`, which parses the raw log from its start after the shards have parsed it already. At 248,545 processes
the pass took 5.82 s of a 22.27 s `Plane 2 report` row, on one core (`pool escapes`, a real `bga snapshot` with a stub `bst`). It grows with the log, so
the captures that use the pool, which are the ones the tool advises, wait longest.

## Decomposition

surfaces: `tools/bst_native_build_tracer.py` `report_escapes`, `shard_records`; the escape reader in `tools/native_trace/`
inputs: a log in one shard and in several; events in time order across shards; a capture without a ledger
track: judgement: the reader inside the shards, or beside them on a free core

## Required Fix

The escape reader takes its events from the pass that the shards already make, or runs beside it, and `jobserver_escapes` stays the same.

## Out of Scope

What counts as an escape.

## Acceptance Test

At 248,545 processes with `--jobserver auto` the `Plane 2 report` row is at least 4 s shorter than on `e9256cf33`, interleaved, and the report's sha256 is the same.
