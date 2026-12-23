# UX-3040: the report does not say memory kept the pool narrow, or beside which job

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-2667`'s advisor (round 273) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`UX-2667`: after a lull the pool can stand at 5 of 31 tokens until one element ends, and builds wait. The ledger's row says
`"cause": "rss_over_width", "reason": "rss over width"`: no element, no size. A reader sees a slow build with memory free.

```text
$ python3 narrow.py <the lull case's ledger>
1600 s, widest 31, drained in lulls 26, narrow for 1579 s, longest 1579 s, down to 5
```

## Decomposition

surfaces: `tools/jobserver/controller.py` (the row's reason), `tools/bst_native_build_tracer.py` (the pool's block)
guards: the lull case's ledger gives one line with the element, its job's size, the width and the time; a build with no drain gives none
gap: the cost of the memory limit is in the ledger and in no sentence
track: judgement

## Required Fix

The withdraw's reason names the element and the job size its sum used. The report says how long the pool stood under the
builders for it, and beside which element.

## Out of Scope

The gate's sums (`UX-2667`); the guide (`UX-2655`).

## Acceptance Test

The lull case's ledger yields that line, and a ledger with no such drain yields none (container).
