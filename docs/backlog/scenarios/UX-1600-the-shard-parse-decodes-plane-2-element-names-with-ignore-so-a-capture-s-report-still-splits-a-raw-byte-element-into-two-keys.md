# UX-1600: the shard parse decodes Plane 2 element names with ignore, so a capture's report still splits a raw-byte element into two keys

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 187's track B review of `UX-1546` | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`UX-1546` made `read_pid_to_element` and `read_jobserver_tool_pids` decode a raw-byte element name with
`surrogateescape`, so the hook's raw log and the ledger agree on one key. The capture's report does not read those two
functions: it takes its pid-to-element and tool-pid maps from the shard parse (`JobserverReads`, `UX-1440`), which
decodes the raw log with `ignore`. Measured by the scratch script `shard1546.py` (track B scratchpad, round 187): the
shards give `pid_to_element {5: 'e.bst'}`, while the ledger row keeps `'e\udcff.bst'` (the `UX-1512` canon). One raw-byte
element therefore reaches the report under two keys.

## Decomposition

surfaces: `tools/jobserver/` shard parse (`JobserverReads`, `UX-1440`) and its element decode; the capture report's pid-to-element and tool-pid maps
guards: a capture pin with one raw-byte element, the report's token table
gap: the shard parse keeps `ignore`, so the report reads two keys for one element
track: bounded

## Required Fix

Decode element names in the shard parse with `surrogateescape`, or carry a second decode for the jobserver maps. The
owner decides which; the two differ in what the shard parse keeps for every other Plane 2 consumer.

## Out of Scope

Other Plane 2 consumers' display of a raw-byte element name.

## Acceptance Test

A capture with one raw-byte element yields one key in the report's token table.
