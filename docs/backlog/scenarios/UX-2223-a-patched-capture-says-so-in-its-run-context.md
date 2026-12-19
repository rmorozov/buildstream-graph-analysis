# UX-2223: a patched capture says so in its run context

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** UX-2213 | **Found by:** breaker on the MVP merged head a75507c63, 2026-12-15 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_patched_capture_names_its_patch.py`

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

## Attacks

### Pass 1, on the Decision (breaker design pass, `e10c650d5`)

Probes call `bga.disclosure.gaps` and `VOCABULARIES["version"].admits` from `/tmp/claude-0/r224-brk-design/`.

1. disclosure · `bst_patch_version` comes from the check line, whose version is
   `getattr(buildstream, "__version__", "unknown")` (bst_patch.py `main`). `VOCABULARIES["version"]` refuses
   `unknown` and `2.8.2.dev0+gabc` (admits False) with fallback None, and one refused value makes `bga bundle`
   raise "nothing was written" (bundle.py `_refuse`). **Medium.** Name the class and a fallback that cannot
   refuse the export; put `unknown` in the guard.
2. pre-existing · `plane2/v3`'s policy names no jobserver key: `gaps("plane2.json", ...)` over
   `{jobserver, jobserver_seed, bst_patch}` returns all three, so a jobserver capture's bundle is refused today,
   and `bst_patch` in the tracer's report adds one more. **Medium.** Say whether this row's `disclosure.py` edit
   covers plane2 or only `run-context/v9`'s `jobserver.*` (whose `bst_patch*` paths also gap today).
3. route · capture-context is written in `take_snapshot` (bga_snapshot.py:366) before the tracer runs; the
   only version known then is `main`'s preflight (line 964), whose result is dropped today. Threaded through,
   capture-context and the report read two check runs (964 and tracer 12281) that can name two versions.
   **Low.** Name which run is the record, or carry one into the other.
4. route · the version when the check line is absent or malformed (rc 0, no "check passed on BuildStream X;")
   is unspecified: absent key, null or "unknown" each read differently against "null - not absent". **Low.**

Tried with no break: a stock capture reaches none of it: `_capture_context` and `_jobserver_block` get nothing
when `--bst-patch` is unset, and the guard's "writes it as None always" mutation reds the stock arm;
`run_instance.jobserver` copies the block whole (analyzer.py:186), so `_RUN_INSTANCE_HINT` is the one schema.

## Outcome

**Gap:** `r.json` and `run-context.json` carried no key naming the patch; capture-context read `jobserver: auto 4 seed=3`.
`bga.disclosure.gaps("run-context.json", "run-context/v9", ...)` on `jobserver.bst_patch_version` of `unknown` or
`2.8.2.dev0+gabc`: refused by `VOCABULARIES["version"]` (no fallback), so `bga bundle` would raise. `gaps("plane2.json",
"plane2/v3", [{"schema": "plane2/v4", **report_block(...)}])` over one acquire and one release: 20 gaps, none of them mine.

**Close:** `preflight` returns `(argv, version)` (check line, else `unknown`). The tracer's report, `_jobserver_block` and
capture-context carry `bst_patch: jobserver` and the version on a patched capture only; the stock arm has no key.
`tests/unit/test_a_patched_capture_names_its_patch.py`: 21 passed. 238 files naming the touched modules: 3844 passed, 8 failed;
base `a3a327b1a` fails 6 of them already (gated-file count 24 vs 25, `UX-2220` shape, selector max, `--check`); the two
mine, the contract key count (659 -> 661, guide edited) and the new row's README line (orchestrator's), are named below.

| Attack | Answer |
|---|---|
| 1 version refused by the export | new `bst_version` vocabulary: `\d+(\.\d+)*` or `unknown` kept, any other (a dev build names a commit) pseudonymized with fallback `b-`, so no check-line value refuses the export; guard runs `_Anonymizer.rewrite` over `2.8.2`, `unknown`, `2.8.2.dev0+gabc` |
| 2 plane2/v3 names no jobserver key | not small (20 top-level gaps, nested maps and series): filed `UX-2230`; `run-context/v9` covers `jobserver.bst_patch` and `jobserver.bst_patch_version` here |
| 3 two reads | `main` reads once; `take_snapshot` writes it to capture-context and hands it to the tracer as the hidden `--bst-patch-version`; the tracer's own check must name the same version or refuses (`BST_PATCH_CHANGED`); the report records the tracer's read, equal by that refusal (an env var leaked between in-process runs, so argv) |
| 4 line absent or malformed | version `unknown`, key present; guard: empty, no version, no `;`, no `bga: bst-patch:` prefix |

| mutation | result |
|---|---|
| `_jobserver_block` drops the two keys | 3 failed, 18 passed |
| `_jobserver_block` writes them as None always | 1 failed (stock arm) |
| report keys written on a stock capture | 1 failed |
| capture-context prints the line on a stock capture | 1 failed |
| tracer argv carries `--bst-patch-version` on a stock capture | 1 failed |
| tracer's mismatch refusal removed | 1 failed |
| `preflight` returns `unknown` always | 2 failed |
| `bst_version` fallback `None` | 1 failed |
| snapshot hands `unknown` whatever `main` read | 2 failed |

**Deviation:** `dev_sizes.py --adopt --force` for five growing files (`bga/disclosure.py` +5, `bga/schemas.py` +8,
`tools/bga_snapshot.py` +20, `tools/bst_native_build_tracer.py` +14 and `main` 670 -> 677, `tools/jobserver/bst_patch.py` +5;
`ledger.py` -2 came with the adopt); `test_the_loop_stays_fast.py` CEILING max 240 -> 243 (one new file naming `bga.cli`; the base
measures 242); `tests/unit/test_the_bst_patch_refuses_moved_code.py` and `test_the_patched_pool_seeds_its_full_width.py`
stubs return the tuple; `docs/guides/json-contracts.md` key count 659 -> 661; the bundle's pseudonym fallback is a class `b-` one,
a version is not a binary.
