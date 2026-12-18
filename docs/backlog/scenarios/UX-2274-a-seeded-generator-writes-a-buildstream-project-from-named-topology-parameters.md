# UX-2274: a seeded generator writes a BuildStream project from named topology parameters

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-2270 | **Found by:** Ruslan, 2026-12-18 (the scenario lab, UX-2270's route) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_topology_is_named_by_its_parameters.py

## Motivation

The owner's scenario lab (UX-2270) runs real bst, make, ninja and the LLVM and GCC tools with fake work at N
virtual cores, to find corner cases and per-tool costs across graph topologies, with no speed claims. This row is
the owner's topologies: thin and narrow, wide, giant and small recipes, heavy linkage.

## Decomposition

surfaces: tools/vcpu/topology.py, tests/unit/test_a_topology_is_named_by_its_parameters.py
guards: the one named below, plus the lane's shared walk guard
gap: the row does not exist
track: an implementer track on the model its block names, in a worktree

## Required Fix

Build the row the Decision below names, to its Guard and Mutation.

## Decision

The row as UX-2270's Decision v4.3 shapes it; "v4's", "v3.1's" and the lettered sections name parts of that
Decision, which is the full record:

```text
UX-2274    a seeded generator writes a BuildStream project from named topology parameters
Files:     tools/vcpu/topology.py, tests/unit/test_a_topology_is_named_by_its_parameters.py
Size:      ~640 (topology ~410, guard ~230)
Route:     (a), with Low (a): the name is topo-<sha12> of the canonical project parameters, the generator's
           version and the staged toolchain's manifest sha; the full sha256 sits in bga-topology.json; cores,
           arms, tenant, repeats and seeds belong to the lab plan, not the hash. bga-topology.json carries
           `defaults` (seconds per kind, `probe_s` 0), W (declared work) and CP (critical path) for C4. v4.3:
           every LTO function noinline and used; `partitions` P declares `ltrans0`..`ltrans<P>`, main the last
Guard:     v4's, plus: two plans over one project (cores 4 vs 64) give one name; a toolchain manifest change gives
           another; `defaults` round-trips; a `wide` W 128 x 256 units at 1 s gives W 32768 s and CP 32 s; an LTO
           element with partitions 4 declares five ltrans keys and writes noinline on each function
Mutation:  hash the plan with the project (two plans, two names: reds); also v4's
Class:     product
Invariant: none (writes files)
Proof:     none outside systems code
Model:     sonnet high (dev_track_model.py: a written Decision)
```

## Out of Scope

Speed claims and calibration to a real host (the owner's re-scope, UX-2270); contention, which fake work cannot model.

## Acceptance Test

The guard in the block above passes, and its named mutation reddens it (the `falsify` skill).

## Outcome

**Gap measured.** `tools/vcpu/topology.py` did not exist (`ls tools/vcpu` at base 77d8d380e: no such directory).

**Built.** `tools/vcpu/topology.py` (543 lines after ruff format) and `tools/vcpu/__init__.py` (the brief's one line).
`python3 -m tools.vcpu.topology --seed S [--family F] [--param k=v ...] --out DIR (--toolchain-manifest FILE | --toolchain-sha HEX)`
writes `DIR/topo-<sha12>/` with `project.conf`, `elements/*.bst`, `src/<element>/` (units, Makefile, build.ninja or
CMakeLists.txt), `files/toolchain` and `bga-topology.json`. All six families, the parameter table of (a) and its ranges.

**Close measured.** Guard: `python3 -m pytest -n 2 -q tests/unit/test_a_topology_is_named_by_its_parameters.py`
gives `51 passed`; `ruff check` and `ruff format --check` clean. Host checks run: make-linked fanin-libs and
layered trees resolve every symbol; the 4-partition LTO element at -O2 prints exactly `ltrans0`..`ltrans4` under
`gcc -v`; ninja, cmake-make and cmake-ninja builds of a generated element each exit 0 (manual run).

**Mutation table** (copy of the file, mutate, run, restore; final run `51 passed`):

| Mutation | Reddened | Count |
|---|---|---|
| plan hashed with the project | two-plans-one-name, the five plans that differ | 5 failed, 43 passed |
| hash the raw override dict (before resolving defaults) | two spellings, seed, two-plans | 7 failed, 41 passed |
| unit seconds from one global RNG | byte-identical trees, per-element draw | 2 failed, 46 passed |
| drop noinline | five ltrans/noinline case, host gcc partition count | 2 failed, 46 passed |
| toolchain sha not hashed | manifest change gives another name | 1 failed, 47 passed |
| generator version not hashed | version hashed | 1 failed, 47 passed |
| ltrans keys P not P + 1 | partitions 4 declare five keys | 1 failed, 47 passed |
| drop `--no-undefined` | missing symbol fails the link | 1 failed, 47 passed |
| CP ignores jobs | wide 32 s, chain sum | 2 failed, 46 passed |
| CP start = sum of dependencies | layered 2x2 hand figures, slowest-dependency case | 2 failed, 49 passed |
| CP start = min of dependencies | slowest-dependency case (seed 1, 3 x 2 layers) | 1 failed, 50 passed |
| CP = last element's end, not the max | slowest-dependency case | 1 failed, 50 passed |
| drop `wpa` from an element's duration | LTO CP case at link_s 2 (CP 11.5, W 19) | 1 failed, 50 passed |

**Deviations and readings of the Decision.**

- The generator `--seed` is part of the hash (it fixes the bytes); "seeds" excluded from it are the lab plan's
  `seeds`, kept in `plan` beside `cores`, `arms`, `tenant`, `repeats`.
- `bga-topology.json`: `steps[<element>.bst][kind][key]` (cc1 key `u_0003.c`, as key the object's basename, link key
  the artifact, lto1 keys `wpa` and `ltrans<K>`, as `ltrans<K>`); `defaults` carries the kinds and `probe_s` 0; W is
  the sum of every declared second; CP is the longest path of per-element durations with an element's compile steps
  spread over `cp_jobs` (max_jobs if an integer, else 1: the conservative deadline); `critical_path(topo, jobs)`
  recomputes it. The wide 128 x 256 case needs `max_jobs=8` and `link_s=0` (the default link_s is 0).
- Defaults chosen by this row (the table named none): family layered, depth and width 4, edge_p 0.5, unit_s
  `1.0,0.5`, link_inputs 16, make, builders 4, max_jobs `N`; `units` defaults to 8, or `giant:256@0.1,narrow:2`
  for `mixed`. Added `lto_as_s` (the as step of an LTRANS, default 0).
- An lto element is an executable of partitions + 1 units (P functions, `main` last), overriding `units`; no
  element links against an executable (`link-final`, lto). `dtlto` is recorded only, not written as elements.
- `files/toolchain` holds a placeholder unless `--toolchain-dir` is given; stage.py's manifest format (UX-2272) is
  not read: the sha is of `--toolchain-manifest`'s bytes or `--toolchain-sha`.
