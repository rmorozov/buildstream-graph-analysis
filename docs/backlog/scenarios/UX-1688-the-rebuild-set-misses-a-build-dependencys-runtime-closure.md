# UX-1688: the rebuild set closes over build edges only, so it misses a build dependency's runtime closure

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 192 Codex re-review, 2026-12-05 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** test_rebuild_set.py

## Motivation

`tools/bst_rebuild_set.py` closes a cut upward over `build` edges and skips `runtime` ones. BuildStream's cache key covers the build scope: build dependencies plus their runtime closure, recursively. With `lib -runtime-> app -build-> top`, cutting `lib` gives `[lib]`, but `lib` is staged in `top`'s sandbox and is in `top`'s key, so `top` rebuilds too. The delete set under-counts, and the capture builds less than the cut asked for. UX-1578's `compute_rebuild_triggers` (`bga/graph/edg.py`) already takes BuildStream's rule.

## Decomposition

Surfaces: `rebuild_set` and `build_successors` in `tools/bst_rebuild_set.py`; `tests/unit/test_rebuild_set.py`. Input classes: runtime-only edge into a leaf; runtime edge under a build edge; build chain.

## Required Fix

`rebuild_set` returns every element whose cache key covers a cut: an element is in the set when a path from a cut reaches it and the path's last edge is a `build` edge, plus the cuts themselves.

## Out of Scope

`bga`'s own relation (`compute_rebuild_triggers`, settled in UX-1578). Re-capturing anything cut with the old set.

## Acceptance Test

`rebuild_set` on `lib -runtime-> app -build-> top` cut at `lib` returns `["lib.bst", "top.bst"]`, not `app.bst`; `test_runtime_edges_do_not_propagate_a_rebuild` keeps `[lib]` for the lone runtime edge. A mutation back to the build-edge closure reddens the new case.

## Outcome

### The gap, measured

```text
$ python3 -m pytest -q tests/unit/test_rebuild_set.py     (the three new cases, on main's closure)
FAILED test_a_runtime_edge_under_a_build_edge_rebuilds_the_build_dependent
FAILED test_a_runtime_chain_under_a_build_edge_is_followed_to_its_end
FAILED test_a_build_edge_then_a_runtime_edge_then_a_build_edge
3 failed, 12 passed in 0.38s
```

`lib -runtime-> app -build-> top` cut at `lib` gave `["lib.bst"]`.

### The close, measured

`rebuild_set` walks every edge from the cuts, then takes the cuts plus each build successor of an element it reached:
an element is in the set when a path from a cut ends in a `build` edge. A runtime-only dependent keeps its key.

```text
$ python3 -m pytest -q tests/unit/test_rebuild_set.py
15 passed in 0.37s       (lib/top case: ["lib.bst", "top.bst"]; lone runtime edge: ["lib.bst"])
```

| mutation | result |
|---|---|
| walk build edges only (`stack.extend(successors...)`, main's closure) | 3 failed |
| return every reached element (runtime dependents too) | 4 failed, `test_runtime_edges_do_not_propagate_a_rebuild` among them |

### Deviation

None. Docs: the module docstring, `capture-workflow.md`'s upward-closed section and `cli.md`'s `--cut` line now state the
key rule.
