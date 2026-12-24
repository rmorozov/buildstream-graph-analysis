# UX-3272: the recc block hides failed lookups, the time on the network, and an all-hit element's saving

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the shared cache design, round 287, 2026-12-24 | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_what_recc_s_cache_was_worth_is_read.py`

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

## Decision

The statsd parser moves to `recc_statsd.py` and reads the lookup, fetch and upload lines too; `recc_worth.py` prices. A lookup that failed is a
`query_action_cache` line with neither a hit nor a miss. An element whose units compiled is priced from its own compiles, one that is all hits
from the `recc` blocks of a Plane 2 report named with `bga capture report --recc-price-from`, else it is `unpriced`. A finding,
`recc-cache-worth`, says it. A sidecar older than this row reads `network: null`, never 0.
Files: `tools/native_trace/recc_statsd.py`, `tools/native_trace/recc_worth.py`, `tools/native_trace/recc_cost.py`, `bga/recc_findings.py`
Mutation: misses left out of the failed ones; an old sidecar read as 0; the saving gross; an unpriced element at 0; a price of its own replaced
Class: product
Invariant: with no server in BuildStream's configuration a capture reads, starts and says nothing it did not before

## Required Fix

Per element: `lookup_failed` (blocks that looked up, less hits, less misses), the summed milliseconds of lookup, fetch and upload, and the CPU
saved net of recc and `-M`. With no miss of its own an element is priced from an earlier capture that the reader names, else said to be
unpriced, never 0.

## Out of Scope

Wall time saved: that is two captures compared. Shared hits against local ones (`UX-3273`).

## Acceptance Test

The three round trips and the killed server above, read by bga: 100 failed lookups, lookup and fetch within 5% of recc's own lines, and an
all-hit element unpriced without a reference and priced with one (container).

## Outcome

Closed 2026-12-24, round 297. Captures of `examples/19-recc-cache-only`, 257 units, 4 vCPUs, real bazel-remote
([commands](../../audits/data/round-297-recc/commands.txt) 1). `network` equals the sums of recc's own lines in the element's log, to the millisecond:

```text
arm                       hits   misses   failed   lookup ms   fetch ms   capture s
round trip under 1 ms      257        0        0         874        647         9.8
10 ms                      257        0        0       6,349      3,361        14.3
40 ms                      257        0        0      22,033     11,193        26.3
server killed mid-build      0       51      206         726          0        54.5
```

```text
recc's cache answered 257 of 257 lookups, with no compile to price the hits from
the same with --recc-price-from the first machine's report:
recc's cache answered 257 of 257 lookups and saved 7.3 s of CPU
```

Mutations, each red: misses left out of the failed ones; lookups uncounted; fetches unread; an old sidecar read as 0; a gross saving; an unpriced
element at 0; a price of its own replaced; a report with no `recc` block accepted; a failure called information; a compile that a signal ended
priced at 0; a line that did not parse counted.

The breaker found the last two on the first version, and a report or a sidecar of another shape that ended in a traceback.

One machine, no server: `bga capture run` of `giant.bst` on main `f0105b946` and here prints the same text once times, counts and
random names are masked, and leaves the same files. The report's `recc` block has three more keys.

Deviation: 206 lookups failed, not the 100 of the Motivation, on larger units and one run. The saving is CPU alone, and an earlier report prices by
the element's mean compile, so units that changed since are priced as they were.
