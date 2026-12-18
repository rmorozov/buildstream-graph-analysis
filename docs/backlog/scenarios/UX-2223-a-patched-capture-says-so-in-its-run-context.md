# UX-2223: a patched capture says so in its run context

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** UX-2213 | **Found by:** breaker on the MVP merged head a75507c63, 2026-12-15 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

Nothing in the report, the run-context jobserver block or the snapshot's capture-context marks a run as patched
(`r.json` has no key naming the patch; capture-context reads `jobserver: auto 4 seed=3`). `UX-2216`'s comparison
needs it.

## Decomposition

surfaces: the run-context jobserver block, capture-context, the report's run section
guards: a patched capture's run context carries `bst_patch: jobserver`
gap: the switch reaches the launcher only
track: bounded: one key, written where the seed is written

## Required Fix

The run context and capture-context name the patch and the BuildStream version it matched.

## Out of Scope

Rendering it on the page.

## Acceptance Test

A patched capture's run context reads `bst_patch: jobserver` and a stock one has no such key (container).

## Decision

```text
Route:     `bst_patch.preflight` returns `(argv, version)` from the check line it reads; the tracer's report and
           `_jobserver_block` carry `bst_patch`/`bst_patch_version` only when patched; snapshot hands the pair to
           `_capture_context`, which prints `bst_patch: jobserver 2.8.2` only on a patched capture
Rejected:  PATH's `bst --version` - another bst off-PATH; the log's live line - after capture-context; null - not absent
Files:     tools/jobserver/bst_patch.py, tools/bst_native_build_tracer.py, tools/bga_snapshot.py, bga/schemas.py,
           bga/disclosure.py, docs/guides/json-contracts.md, tests/unit/test_the_patched_pool_seeds_its_full_width.py,
           tests/unit/test_the_bst_patch_refuses_moved_code.py, tests/unit/test_a_patched_capture_names_its_patch.py
Size:      ~85 (30 code, 5 doc, 50 test)
Guard:     test_a_patched_capture_names_its_patch.py - a tracer run with preflight stubbed to (argv, "2.8.2") writes the
           block's `bst_patch: jobserver` and `bst_patch_version`; a stock run's has neither key; capture-context
           likewise; preflight over a fake launcher echoing the check line returns its version
Mutation:  `_jobserver_block` drops `bst_patch` -> patched reds; writes it as None always -> stock reds
Class:     product
Invariant: none - a report key; no token, pid or pipe
Proof:     "patched, which version" - args.bst_patch (argv) and the check run's stderr, read once before the pool opens
Split:     own track after track A (tracer, bst_patch.py) and UX-2201 (snapshot `main`); before UX-2217
```
