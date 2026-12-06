#!/usr/bin/env python3
"""Expand a set of "cut" elements into the set of artifacts that must be
deleted for those elements - and everything above them - to really
rebuild.

Why this exists
---------------
Capturing a real timeline from a real, well-maintained BuildStream
project (round 6's goal: `freedesktop-sdk`) runs into a hard practical
wall. Building such a project from source takes many hours, because the
bottom of it is a full compiler bootstrap; but building it *with* the
project's own artifact cache enabled produces a capture in which nothing
was built at all, only pulled. Neither is a usable timeline.

The way out is to build against the cache and then delete a chosen,
bounded subgraph's artifacts, so exactly that subgraph rebuilds from
source with its real dependencies, its real parallelism and its real
per-element durations, on top of a cached base.

Deleting an arbitrary set does not work. BuildStream decides to build an
element when *its own* artifact is missing; a cached dependent is never
rebuilt and never asks for its dependencies at all. So deleting a
mid-level element alone changes nothing observable: its cached dependents
still satisfy the build. The delete set has to be **upward-closed** over
cache keys - every element whose key covers a cut, including the requested
target itself, or the build stops short of it.

That closure is what this computes, from the same `graph.json` that
`tools/bst_show_to_graph.py` already produces, so the rebuild set is a
reproducible function of (project, target, cuts) rather than a
hand-maintained list that silently drifts.

Cache-key closure
-----------------
An element's key covers its build scope: its build dependencies plus their
runtime closure, recursively (`UX-1688`). So a cut reaches an element along
any path whose last edge is `build`; a runtime-only dependent keeps its key.

Usage
-----
    tools/bst_show_to_graph.py PROJECT_DIR TARGET graph.json
    tools/bst_rebuild_set.py graph.json --cut components/openssl.bst \\
                                        --cut components/expat.bst
"""

HELP = """Expand a set of "cut" elements into the artifacts that must be deleted
for those elements - and everything above them - to really rebuild.

The set has to be upward-closed over cache keys: BuildStream builds an
element only when its own artifact is missing, so a cached dependent never
asks for its dependencies at all. A key covers the build dependencies and
their runtime closure, so a rebuild reaches an element along any path whose
last edge is a build edge.

Why this exists, and the captures it produced: this module's own
docstring, and docs/audits/round-11.md.
"""
import argparse
import json
import sys
from collections.abc import Iterable

from bga.run_store import GRAPH_MEMBER, refuse_unresolved

# UX-1385: the positionals `@last`/`@prev` name, and which file of that snapshot each takes.
SNAPSHOT_ARGUMENTS = {"graph_json": GRAPH_MEMBER}


def build_successors(dependencies: Iterable[dict]) -> dict[str, list[str]]:
    """`{predecessor: [successors]}` over `build` edges only."""
    successors: dict[str, list[str]] = {}
    for dep in dependencies:
        if dep.get("dependency_type") == "runtime":
            continue
        successors.setdefault(dep["predecessor"], []).append(dep["successor"])
    return successors


def rebuild_set(graph: dict, cuts: Iterable[str]) -> list[str]:
    """Return the sorted cuts plus every element whose cache key covers one.

    Every cut must exist in the graph; a typo'd or out-of-closure cut is
    an error rather than an empty contribution, because silently
    dropping one would produce a capture with fewer rebuilt elements
    than intended and nothing to say so.
    """
    known = {element["uid"] for element in graph["elements"]}
    missing = sorted(set(cuts) - known)
    if missing:
        raise KeyError("cut elements not present in the graph: " + ", ".join(missing))

    any_edge: dict[str, list[str]] = {}
    for dep in graph["dependencies"]:
        any_edge.setdefault(dep["predecessor"], []).append(dep["successor"])
    successors = build_successors(graph["dependencies"])

    # Every element a cut reaches over any edge; a build edge out of one is a key the cut covers.
    reached: set[str] = set()
    stack = list(cuts)
    while stack:
        uid = stack.pop()
        if uid in reached:
            continue
        reached.add(uid)
        stack.extend(any_edge.get(uid, ()))
    closure = set(cuts) | {successor for uid in reached for successor in successors.get(uid, ())}
    return sorted(closure)


def main() -> int:
    parser = argparse.ArgumentParser(description=HELP, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("graph_json", help="graph.json from tools/bst_show_to_graph.py.")
    parser.add_argument(
        "--cut",
        action="append",
        default=[],
        required=True,
        metavar="ELEMENT",
        help="Element to rebuild, with everything above it. Repeatable.",
    )
    parser.add_argument(
        "--count-only",
        action="store_true",
        help="Print only the size of the resulting set.",
    )
    args = parser.parse_args()

    if (refused := refuse_unresolved(args, SNAPSHOT_ARGUMENTS)) is not None:
        return refused

    with open(args.graph_json, encoding="utf-8") as handle:
        graph = json.load(handle)

    try:
        elements = rebuild_set(graph, args.cut)
    except KeyError as error:
        print(error.args[0], file=sys.stderr)
        return 1

    if args.count_only:
        print(len(elements))
    else:
        print("\n".join(elements))
    return 0


if __name__ == "__main__":
    sys.exit(main())
