# UX-2843: the declared-against-used check never reads `build-depends:`

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the outsider walk's round 5, 2026-12-23 (`/mnt/project-files/outsider-walk-2026-12-23/`) | **Serves:** R2, R3 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_build_depends_reaches_the_declared_check.py`

## Motivation

`read_declared_build_deps` (`tools/bst_native_build_tracer.py`) loops over `depends:` only. Three elements that differ
only in the key they use:

```text
{'a.bst': ['dep.bst'], 'b.bst': [], 'c.bst': []}     depends / build-depends / runtime-depends
```

In freedesktop-sdk 972 element files use `build-depends:` and 723 `depends:`. Build edges between traced elements that
appear in none of used, unused, aggregating, skipped or uncovered: 469 of 597 on the cold capture, 90 of 129 on the
incremental one, 4 of 10 on LLVM's. A project that writes `build-depends:` throughout gets five zeros and `available:
true`. `bga/project_graph.py` has the right triple of keys already.

The most valuable edge of the 2026-12-20 capture, libxml2 on doxygen (−78.3%, 42.3 min), is one of the silent ones,
though libxml2's log shows `/usr/bin/doxygen -q` ran.

## Decomposition

surfaces: `read_declared_build_deps`, `declared_vs_used_dependencies`'s counts, `bga correlate`'s dependency lines
inputs: the three keys, a dict with `type:`, a list-valued filename, an include that adds the key, a junction edge
journey: example 07's journey
gap: most declared build edges are neither confirmed nor questioned, and nothing says so

## Required Fix

The declared set comes from the reader `bga/project_graph.py` uses, or from the run's recorded graph. An edge between
traced elements that lands in no bucket is counted and printed.

## Out of Scope

Deciding whether an executed tool could be dropped.

## Acceptance Test

The three-element fixture reads its dependency under both build keys and not under the runtime one; example 07
rewritten with `build-depends:` gives the same verdict. Reading `depends:` alone reddens both, and the five buckets
plus the uncounted line sum to the declared edges.

## Outcome (round 263, 2026-12-23)

`read_declared_build_deps` reads both build keys, a list of filenames and a junction edge, and leaves out `type: runtime`
and `runtime-depends:`. Against the recorded graph of the incremental freedesktop-sdk capture it reads 653 of 699 build
edges; the rest come from an include or an option, and the verdict's note says those are not compared.

`python3 -m pytest -q -n0 tests/unit/test_build_depends_reaches_the_declared_check.py` prints `8 passed`; under the mutation:

| mutation | output |
|---|---|
| `build-depends` left off the two keys read | 4 failed, 4 passed |

Deviation: the edges an include adds are named in the note, not counted. The tracer has the element files and not the
recorded graph, so the count would need a second reader.
