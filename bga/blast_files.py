"""UX-3451: `bga blast --no-cost` with no run and no `bst`, answered from the `.bst` files as `bga churn` reads them.

An upper bound for this project's own elements, and what it cannot see is said: a junction is not read, so
whatever is behind one feeds all that uses it.
"""

import os
from typing import Optional

from . import blast as blast_mod
from . import sources as sources_mod
from .churn import Replay
from .ingest.models import DependencyEdge, Element, Graph
from .project_graph import UNBUILT_KINDS, ProjectError, ProjectGraph, printable

_BOUND = "An upper bound: read without BuildStream, so what the files leave open counts as a rebuild."
_JUNCTION = (
    "What is behind a junction is neither read nor counted: a change there counts for all that uses the junction."
)
_JUNCTION_URL = (
    "What is behind a junction is not read, so an element there can use this url too, and all that uses it rebuild."
)
_VARIABLE = "A source names its url or path with a variable, which is not resolved here, so an element can be missing."


def _targets(project: ProjectGraph, asked: list) -> list[str]:
    """The elements to read the graph from: those asked for, else the project's defaults; `[]` is every element."""
    declared = asked or blast_mod.declared_default_targets(project.root)
    found = []
    for target in declared:
        head = target.partition(":")[0]  # `x.bst:y.bst` is read as far as the junction
        if head in project.elements:
            found.append(head)
        elif asked:
            raise ProjectError(f"--target {target} is not an element here.")
    return sorted(set(found))


class _Built:
    """The graph BuildStream would build: a junction or a link is no element, and what is behind it feeds its users."""

    def __init__(self, project: ProjectGraph, targets: list):
        Replay(project, [])  # refuses a cycle
        kept = project.closure(targets) if targets else set(project.elements)
        self.known = {name for name in kept if project.elements[name] not in UNBUILT_KINDS}
        self._above: dict[str, set] = {}
        below: dict[str, set] = {}
        for before, after, how in project.edges:
            self._above.setdefault(before, set()).add(after)
            below.setdefault(after, set()).add((before, how, (before, after) in project.runtime))
        self._kinds = project.elements
        nearest = {name: {before for before, _, _ in rows} for name, rows in below.items()}
        edges = {
            (before, name, how, runtime)
            for name in self.known
            for direct, how, runtime in below.get(name, ())
            for before in self._through(direct, nearest)
            if before in self.known
        }
        self.graph = Graph(
            elements=[Element(uid=name, element_kind=project.elements[name]) for name in sorted(self.known)],
            dependencies=[DependencyEdge(*edge[:3], also_runtime=edge[3]) for edge in sorted(edges)],
            bst_global_options=[],
        )

    def _through(self, name: str, neighbours: dict) -> set[str]:
        """`name`, or the elements nearest to it past every junction and link."""
        found, seen, stack = set(), set(), [name]
        while stack:
            at = stack.pop()
            if at in seen:
                continue
            seen.add(at)
            if self._kinds[at] in UNBUILT_KINDS:
                stack.extend(neighbours.get(at, ()))
            else:
                found.add(at)
        return found

    def fed(self, names) -> set[str]:
        """The elements of the graph that `names` are, or that use a junction or link among them."""
        return set().union(*(self._through(name, self._above) for name in names)) & self.known


def _expanded(url: str, aliases: dict) -> str:
    """`alias:rest` as the url it stands for."""
    alias, colon, rest = url.partition(":")
    return aliases[alias] + rest if colon and alias in aliases else url


def _is_url(target: str, project: ProjectGraph) -> bool:
    return "://" in target or target.startswith("git@") or target.partition(":")[0] in project.url_aliases


def _sourcing(project: ProjectGraph, inventory: dict, target: str) -> set[str]:
    """The elements whose fetched source is `target`, by its alias, its url or the identity a report prints."""

    def spellings(url: str) -> set[str]:
        return {sources_mod.normalize_url(url), sources_mod.normalize_url(_expanded(url, project.url_aliases))}

    wanted = spellings(target)
    return {
        name
        for name, resources in inventory["elements"].items()
        for resource in resources
        if resource.get("keying") != "content"
        and wanted & (spellings(str(resource.get("declared") or "")) | {resource.get("identity")})
    }


def _junction_of(project: ProjectGraph, names, target: str) -> Optional[dict]:
    """`blast/v1`'s `junction` for the first one among `names`."""
    name = next((name for name in sorted(names) if project.elements[name] == "junction"), None)
    if name is None:
        return None
    source = next(iter(project.sources[name]), {})
    known = {"name": name, "source_kind": source.get("kind"), "url": source.get("url"), "behind_count": None}
    return {**known, "checkout": source.get("path") if source.get("kind") == "local" else None}


def _why_nothing(project: ProjectGraph, target: str, url: bool, named: set) -> str:
    """Why the target feeds no element here."""
    if named:
        return f"No element of this graph uses {', '.join(sorted(named))}."
    if url:
        return f"No source read here is {target}, so a commit to it re-keys no element that could be read."
    if target.endswith(".bst") and os.sep not in target:
        return "No element of that name is in this graph. Check the spelling, or pass a path or a repository url."
    path = blast_mod._in_project(target, project.root)
    if path.split(os.sep)[0] == "..":
        return f"{target} is outside the project, and no source here stages it."
    if not blast_mod._exists_inside(project.root, path):
        return f"{target} was not found: no file, element or source here has that name. Check the spelling."
    return f"No element file reads {path} and no source stages it, so a change to it re-keys no element here."


def _resolved(project: ProjectGraph, built: _Built, inventory: dict, target: str) -> tuple:
    """`(what `answer` takes as given, why nothing matched)`: every reading of the target, together."""
    known = built.known
    readings: dict[str, set] = {}
    if ":" in target and target.partition(":")[0] in project.elements:
        names = set(project._behind_links(target))
        readings["junction" if any(project.elements[n] == "junction" for n in names) else "element"] = names
    name = blast_mod._as_element_name(target, project.root, set(project.elements))
    if name in project.elements:
        file = os.path.normpath(os.path.join(project.element_path, name))
        shape = "junction" if project.elements[name] == "junction" else "element"
        readings[shape] = {name} | project.fed_by([file])
    if sourcing := _sourcing(project, inventory, target):
        readings["url"] = sourcing
    url, why = _is_url(target, project), None
    if not readings and not url:
        path = blast_mod._in_project(target, project.root)
        fed, why = blast_mod._readers(project, path)
        staged = {n for n in fed if any(r.get("keying") == "content" for r in inventory["elements"].get(n, ()))}
        if fed:
            behind = any(project.elements[n] == "junction" for n in fed)
            readings["path" if staged or behind else "include"] = fed
    names = set().union(*readings.values()) if readings else set()
    direct = set() if why else built.fed(names)
    shapes = [shape for shape in ("junction", "url", "path", "include", "element") if shape in readings]
    used = shapes[0] if shapes else "url" if url else "element" if target.endswith(".bst") else "path"
    keying = {"url": "ref", "path": "content"}.get(used)
    kind = blast_mod._kind_of(inventory, direct, keying) if keying else None
    given = (direct, used, keying, kind, _junction_of(project, names, target), shapes or [used])
    return given, why or (None if direct else _why_nothing(project, target, url, names - known))


def _read_under(project: ProjectGraph, url: bool, bounded: bool) -> Optional[str]:
    """What the answer was read under, and what in the project could not be read."""
    said = [_BOUND] if bounded else []
    if "junction" in project.elements.values():
        said.append(_JUNCTION_URL if url else _JUNCTION)
    said += blast_mod._options_read(project, {}, True)[0][:1]
    if any("%{" in str(value) for rows in project.sources.values() for row in rows for value in row.values()):
        said.append(_VARIABLE)
    if gaps := project.unreadable:
        first = printable(f"{gaps[0]['kind']} {gaps[0]['name']}: {gaps[0]['reason']}")
        more = f", and {len(gaps) - 1} more" if len(gaps) > 1 else ""
        said.append(f"Not everything could be read, so an element can also be missing ({first}{more}).")
    return " ".join(said) or None


def blast_from_files(project_dir: str, target: str, targets=()) -> dict:
    """The answer from the `.bst` files alone; raises `ProjectError` where the project cannot be read that way."""
    project = ProjectGraph(project_dir, {})
    read = _targets(project, list(targets))
    built = _Built(project, read)
    resources = {
        name: sources_mod.resources_from_element({"sources": rows}, project._kind_map)[0]
        for name, rows in project.sources.items()
    }
    inventory = sources_mod.build_inventory(resources, {}, project._kind_map)
    inventory["given"], miss = _resolved(project, built, inventory, target)
    found = blast_mod.answer(built.graph, inventory, target, project_dir, None)
    url = found["resolved_as"] == "url"
    return {
        **found,
        "miss": miss,
        "read_from": "files",
        "project_targets": read,
        "read_under": _read_under(project, url, bounded=miss is None),
    }
