"""UX-3451: `bga blast --no-cost` with no run and no `bst`, answered from the `.bst` files as `bga churn` reads them.

An upper bound for this project's own elements, and what it cannot see is said: a junction is not read, so
whatever is behind one feeds all that uses it.
"""

import fnmatch
import os
import re
from typing import Optional

from . import blast as blast_mod
from . import sources as sources_mod
from .churn import Replay, why_not_judged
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


def _matching(project: ProjectGraph, pattern: str) -> list[str]:
    """The elements a target pattern names, as BuildStream reads one: only `**` crosses a directory."""
    if "[" in pattern:
        return fnmatch.filter(project.elements, pattern)  # it can name more here, never fewer
    whole = {"**": ".*", "*": "[^/]*", "?": "[^/]"}
    expression = "".join(whole.get(part, re.escape(part)) for part in re.split(r"(\*\*|\*|\?)", pattern))
    return [name for name in project.elements if re.fullmatch(expression, name, re.DOTALL)]


def _targets(project: ProjectGraph, asked: list) -> list[str]:
    """The elements to read the graph from: those asked for, else the project's defaults; `[]` is every element."""
    declared = asked or blast_mod.declared_default_targets(project.root)
    found: set = set()
    for target in declared:
        # `x.bst:y.bst` is read as far as the junction, and through one that stages this project.
        names = _matching(project, target) if any(c in target for c in "*?[") else project._behind_links(target)
        if not names:
            where = "--target" if asked else "project.conf's default target"
            raise ProjectError(f"{where} {target} is not an element here.")
        found.update(names)
    return sorted(found)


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
            below.setdefault(after, set()).add((before, how))
        self._kinds = project.elements
        nearest = {name: {before for before, _ in rows} for name, rows in below.items()}
        edges = {
            (before, name, how)
            for name in self.known
            for direct, how in below.get(name, ())
            for before in self._through(direct, nearest)
            if before in self.known
        }
        self.graph = Graph(
            elements=[Element(uid=name, element_kind=project.elements[name]) for name in sorted(self.known)],
            dependencies=[DependencyEdge(*edge) for edge in sorted(edges)],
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


def _strings(value):
    """Every string in a source stanza, at any depth."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, (dict, list)):
        for inner in value.values() if isinstance(value, dict) else value:
            yield from _strings(inner)


def _sourcing(project: ProjectGraph, inventory: dict, target: str) -> set[str]:
    """The elements whose fetched source is `target`, by its alias, its url or the identity a report prints."""

    def spellings(url: str) -> set[str]:
        return {sources_mod.normalize_url(url), sources_mod.normalize_url(_expanded(url, project.url_aliases))}

    wanted = spellings(target)
    named = set()
    if _is_url(target, project):  # a submodule, or a plugin that keeps its repository under a key of its own
        named = {n for n, rows in project.sources.items() if any(wanted & spellings(text) for text in _strings(rows))}
    return named | {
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


def _as_link(target: str, root: str) -> Optional[str]:
    """The symlink `target` is, as the project spells it: its text is the source's, whatever it leads to."""
    for full in (os.path.abspath(target), os.path.join(root, target)):
        if os.path.islink(full):
            where, name = os.path.split(full)
            path = os.path.relpath(os.path.join(os.path.realpath(where), name), os.path.realpath(root))
            return None if path.split(os.sep)[0] == ".." else path
    return None


def _paths(project: ProjectGraph, target: str) -> list[str]:
    """What `target` can name in the project: the file that is there, else each place it could have been deleted from."""
    path = blast_mod._in_project(target, project.root)
    if link := _as_link(target, project.root):
        return [path, link]
    if blast_mod._exists_inside(project.root, path):
        return [path]
    root = os.path.realpath(project.root)
    named = [os.path.relpath(full, root) for full in blast_mod._absolute_candidates(target, project.root)]
    return [path, *(name for name in named if name != path and name.split(os.sep)[0] != "..")]


def _re_keys_all(project: ProjectGraph, names) -> Optional[str]:
    """Why a change of `names` is not judged: project.conf itself reads one, for its plugins or an include."""
    for name in sorted(names):
        if why := why_not_judged([os.path.normpath(os.path.join(project.element_path, name))], project):
            return f"{name} is {why}: a change to it can re-key every element, and bga does not judge which."
    return None


def _resolved(project: ProjectGraph, built: _Built, inventory: dict, target: str) -> tuple:
    """`(what `answer` takes as given, why nothing matched)`: every reading of the target, together."""
    known = built.known
    readings: dict[str, set] = {}
    head, colon, rest = target.partition(":")
    head = blast_mod._as_element_name(head, project.root, set(project.elements))  # `elements/x.bst:y.bst` too
    if colon and head in project.elements:
        names = set(project._behind_links(f"{head}:{rest}"))
        readings["junction" if any(project.elements[n] == "junction" for n in names) else "element"] = names
    name = blast_mod._as_element_name(target, project.root, set(project.elements))
    if name in project.elements:
        file = os.path.normpath(os.path.join(project.element_path, name))
        shape = "junction" if project.elements[name] == "junction" else "element"
        readings[shape] = {name} | project.fed_by([file])
    if sourcing := _sourcing(project, inventory, target):
        readings["url"] = sourcing
    url, why = _is_url(target, project), None
    if not url and not readings.keys() - {"url"}:
        read = [blast_mod._readers(project, path) for path in _paths(project, target)]
        why = next((reason for _, reason in read if reason), None)
        fed = set() if why else set().union(*(names for names, _ in read))
        staged = {n for n in fed if any(r.get("keying") == "content" for r in inventory["elements"].get(n, ()))}
        if fed or why:
            readings.pop("url", None)  # a path that a source kind bga does not know names as its own
        if fed:
            behind = any(project.elements[n] == "junction" for n in fed)
            readings["path" if staged or behind else "include"] = fed
    names = set().union(*readings.values()) if readings else set()
    why = why or _re_keys_all(project, names)
    direct = set() if why else built.fed(names)
    shapes = [shape for shape in ("junction", "url", "path", "include", "element") if shape in readings]
    used = shapes[0] if shapes else "url" if url else "element" if target.endswith(".bst") else "path"
    keying = {"url": "ref", "path": "content"}.get(used)
    kind = blast_mod._kind_of(inventory, direct, keying) if keying else None
    given = (direct, used, keying, kind, _junction_of(project, names, target), shapes or [used])
    return given, why or (None if direct else _why_nothing(project, target, url, names - known))


def _read_under(project: ProjectGraph, complaints: dict, url: bool, bounded: bool) -> Optional[str]:
    """What the answer was read under, and what in the project could not be read."""
    said = [_BOUND] if bounded else []
    if "junction" in project.elements.values():
        said.append(_JUNCTION_URL if url else _JUNCTION)
    said += blast_mod._options_read(project, {}, True)[0][:1]
    if any("%{" in str(value) for rows in project.sources.values() for row in rows for value in row.values()):
        said.append(_VARIABLE)
    unread = {(gap["kind"], gap["name"], gap["reason"]) for gap in project.unreadable}
    unread |= {("source", name, reason) for name, reasons in complaints.items() for reason in reasons}
    if gaps := sorted(unread):
        first = printable("{} {}: {}".format(*gaps[0]))
        more = f", and {len(gaps) - 1} more" if len(gaps) > 1 else ""
        said.append(f"Not everything could be read, so an element can also be missing ({first}{more}).")
    return " ".join(said) or None


def blast_from_files(project_dir: str, target: str, targets=()) -> dict:
    """The answer from the `.bst` files alone; raises `ProjectError` where the project cannot be read that way."""
    project = ProjectGraph(project_dir, {})
    read = _targets(project, list(targets))
    built = _Built(project, read)
    resources, complaints = {}, {}
    for name, rows in project.sources.items():
        resources[name], complaints[name] = sources_mod.resources_from_element({"sources": rows}, project._kind_map)
    inventory = sources_mod.build_inventory(resources, complaints, project._kind_map)
    inventory["given"], miss = _resolved(project, built, inventory, target)
    found = blast_mod.answer(built.graph, inventory, target, project_dir, None)
    url = found["resolved_as"] == "url"
    return {
        **found,
        "miss": miss,
        "read_from": "files",
        "project_targets": read,
        "read_under": _read_under(project, complaints, url, bounded=miss is None),
    }
