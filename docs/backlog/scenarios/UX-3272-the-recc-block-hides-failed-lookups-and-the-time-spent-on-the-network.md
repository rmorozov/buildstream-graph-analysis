# UX-3272: the recc block hides failed lookups, the time on the network, and an all-hit element's saving

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the shared cache design, round 287, 2026-12-24 | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

recc counts a lookup that fails as neither a hit nor a miss. With the shared server killed mid-build, 257 units read 121 hits and 36
misses, and nothing says that 100 lookups failed ([commands](../../audits/data/round-287-recc/commands.txt) 2). The capture reads `hits`, `misses` and `compiler_deps`, and drops
`query_action_cache`, `download_blobs` and the uploads, which are the whole cost of distance:

```text
round trip     lookup ms   fetch ms   giant.bst s     (medians of 257 hits)
under 1 ms             5          3           5.7
10 ms                 25         14           7.8
40 ms                 86         44          13.9     slower than no cache, 10.6
```

An element that is all hits has no compile run to price them from, so its saving reads 0 (`UX-1812`'s Outcome prices it by hand).

## Decomposition

surfaces: `tools/native_trace/recc_cost.py`, the `recc` block of `plane2.json`, `docs/guides/json-contracts.md`
inputs: all hits, all misses, mixed, a dead server, a partial file, an element whose units changed since the reference
journey: a CI owner asks what the cache was worth last night
gap: three figures recc writes and nobody reads
track: judgement

## Required Fix

Per element: `lookup_failed` (blocks that looked up, less hits, less misses), the summed milliseconds of lookup, fetch and upload, and the CPU
saved net of recc and `-M`. With no miss of its own an element is priced from an earlier capture that the reader names, else said to be
unpriced, never 0.

## Out of Scope

Wall time saved: that is two captures compared. Shared hits against local ones (`UX-3273`).

## Acceptance Test

The three round trips and the killed server above, read by bga: 100 failed lookups, lookup and fetch within 5% of recc's own lines, and an
all-hit element unpriced without a reference and priced with one (container).
