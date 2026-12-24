"""`UX-1806`: `churn/v1`'s `couplings`, where a key quietly ties a narrow element to a wide one.

Three shapes: a file several elements read, a build tool edited more often than the element it feeds, and an
element that needs another cut from its own repository. Each is priced by replaying the window with that one
tie cut, so a pair whose twin is as wide as itself reads as the little it saves. The cut side is taken to never
move again: an upper bound, tried alone, and the gains overlap.
"""

from collections import Counter, defaultdict

from .graph.edg import _popcount
from .project_graph import ProjectGraph, printable
from .sources import is_building_kind

SHARED_FILE, BUILD_TOOL, SAME_SOURCE = "shared_file", "build_tool", "same_source"
MAX_OWN_COPIES = 2  # a bootstrap twin and its stage: with more readers cut off, the file is simply common
_TOP = 5


def _owned_paths(project: ProjectGraph, files: list) -> set:
    """Each path that keys an element and holds one of `files`: the file, or a directory above it."""
    found = set()
    for path in files:
        while True:
            if path in project.owners:
                found.add(path)
            if not path:
                break
            path = path.rpartition("/")[0]
    return found


class _Window:
    """The replayed commits, as what each one touched, and the masks a cut is priced with."""

    def __init__(self, replay, judged: list):
        self.replay = replay
        self.owners = replay.project.owners
        self.population = set(replay.population)
        self.touched = [_owned_paths(replay.project, files) for files in judged]
        self.hits = [{name for path in paths for name in self.owners[path]} for paths in self.touched]
        self.by_path = defaultdict(list)
        self.by_element = defaultdict(list)
        for at, (paths, names) in enumerate(zip(self.touched, self.hits)):
            for path in paths:
                self.by_path[path].append(at)
            for name in names:
                self.by_element[name].append(at)
        self.successors = defaultdict(set)
        for predecessor, successor, how in replay.project.edges:
            self.successors[predecessor].add((successor, how))

    def shared_files(self) -> list:
        """A file, or several with the same readers, whose widest readers take it further than the others would."""
        together = defaultdict(set)
        for path, names in self.owners.items():
            sharers = frozenset(names & self.population)
            if len(sharers) > 1:
                together[sharers].add(path)
        rows = [self._shared(sharers, paths) for sharers, paths in together.items()]
        return [row for row in rows if row is not None]

    def _shared(self, sharers: frozenset, paths: set):
        blast = {name: self.replay.rekeyed({name}) for name in sharers}
        widest = sorted(sharers, key=lambda name: (-_popcount(blast[name]), name))
        whole = self.replay.rekeyed(sharers)
        cuts = []
        for copies in range(1, min(MAX_OWN_COPIES, len(widest) - 1) + 1):
            left = 0
            for name in widest[copies:]:
                left |= blast[name]
            cuts.append(left)
        commits = sorted({at for path in paths for at in self.by_path[path]})
        saved = [0] * len(cuts)
        for at in commits:
            elsewhere = {name for path in self.touched[at] - paths for name in self.owners[path]}
            base = self.replay.rekeyed(elsewhere)
            before = _popcount(base | whole)
            for i, left in enumerate(cuts):
                saved[i] += before - _popcount(base | left)
        reach = _popcount(whole)
        narrowed = [reach - _popcount(left) for left in cuts]
        best = max(
            range(len(cuts)),
            key=lambda i: (saved[i] * len(cuts) // (i + 1), narrowed[i] * len(cuts) // (i + 1), -i),  # per copy
        )
        if narrowed[best] <= best + 1:  # it spares the readers given a copy, and nothing they carry it to
            return None
        return {
            "shape": SHARED_FILE,
            "paths": sorted(path or "." for path in paths),
            "sharers": sorted(sharers),
            "widest": widest[: best + 1],
            "commits": len(commits),
            "saved_builds": saved[best],
            "reach": reach,
            "reach_cut": reach - narrowed[best],
        }

    def edges(self, direct: Counter) -> list:
        """The build tools and the same-source dependencies whose edge, cut, would have re-keyed less."""
        project, rows = self.replay.project, []
        kinds, repositories = project.elements, project.repositories
        for dependency in sorted(self.population):
            bases = None
            for element in sorted({successor for successor, _ in self.successors[dependency]} & self.population):
                if (dependency, element) in project.runtime:
                    shape = SAME_SOURCE
                    named = repositories.get(dependency, set()) & repositories.get(element, set())
                else:
                    shape = BUILD_TOOL
                    named = is_building_kind(kinds[element]) and direct[dependency] > direct[element]
                if not named:
                    continue
                if bases is None:  # what each of its commits re-keys without it, the same for every edge out of it
                    at_each = self.by_element[dependency]
                    bases = [self.replay.rekeyed(self.hits[at] - {dependency}) for at in at_each]
                row = self._edge(dependency, element, bases)
                if row is not None:
                    row = {"shape": shape, "dependency": dependency, "element": element, **row}
                    rows.append({**row, "element_commits": direct[element]})
        return rows

    def _edge(self, dependency: str, element: str, bases: list):
        closure, mask = self.replay.closure, self.replay.mask
        without = 0
        for successor, how in self.successors[dependency]:
            if successor != element:  # the graph is acyclic, so no other successor's reach goes through this edge
                without |= closure.bits(successor) | (closure.bit(successor) if how == "build" else 0)
        reach, reach_cut = _popcount(closure.bits(dependency) & mask), _popcount(without & mask)
        if reach - reach_cut <= 1:  # it spares the element itself, which is what a dependency is for
            return None
        whole, left = self.replay.rekeyed({dependency}), (without | closure.bit(dependency)) & mask
        return {
            "commits": len(bases),
            "saved_builds": sum(_popcount(base | whole) - _popcount(base | left) for base in bases),
            "reach": reach,
            "reach_cut": reach_cut,
        }


def _name(row: dict) -> str:
    return row["paths"][0] if row["shape"] == SHARED_FILE else f"{row['dependency']} -> {row['element']}"


def couplings(replay, judged: list, direct: Counter) -> list:
    """One row per coupling, most builds saved first; `judged` is each replayed commit's files, `direct` the
    commits that key each element."""
    window = _Window(replay, judged)
    rows = window.shared_files() + window.edges(direct)
    return sorted(rows, key=lambda row: (-row["saved_builds"], row["reach_cut"] - row["reach"], _name(row)))


def _what(row: dict) -> str:
    if row["shape"] == SHARED_FILE:
        others = len(row["paths"]) - 1
        named = printable(row["paths"][0]) + (f" and {others:,} more with the same readers" if others else "")
        widest = printable(", ".join(row["widest"]))
        return f"{named}: read by {len(row['sharers']):,} elements, furthest through {widest}"
    dependency, element = printable(row["dependency"]), printable(row["element"])
    if row["shape"] == SAME_SOURCE:
        return f"{element} needs {dependency} at run time, and both come from one repository"
    return (
        f"{element} build-depends on {dependency}, edited more often ({row['commits']:,} to {row['element_commits']:,})"
    )


def render_couplings(rows: list) -> list:
    cost = [row for row in rows if row["saved_builds"]]
    if not cost:
        return ["Quiet couplings: none that re-keyed a build in this window."]
    shown = cost[:_TOP]
    return [
        f"Quiet couplings (top {len(shown)} of {len(cost):,}; each tie cut alone, its wide side then staying put):",
        f"{'builds saved':>14} {'commits':>7} {'reach':>7} {'if cut':>7}  what ties them",
        *(
            f"{row['saved_builds']:>14,} {row['commits']:>7,} {row['reach']:>7,} {row['reach_cut']:>7,}  {_what(row)}"
            for row in shown
        ),
    ]
