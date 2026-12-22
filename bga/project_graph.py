"""`UX-1800`: a BuildStream project's graph and key files, read from its `.bst` files as BuildStream composes them.

No `bst`, no plugins: true `(?)` branches, then `(@)` under the node, then `(<)` `(>)` `(=)`. The YAML and
its conditions are untrusted: nothing is `eval`ed, and what cannot be read is named in `unreadable`.
"""

import ast
import os
import platform
from typing import Optional

from .sources import keying_of, resources_from_element
from .tools_dispatch import _import_tool

_DIRECTIVES = frozenset({"(<)", "(>)", "(=)"})
_UNBUILT_KINDS = frozenset({"junction", "link"})
_DEPENDS = (("depends", "build"), ("build-depends", "build"), ("runtime-depends", "runtime"))
# Far past any real project, and each refusal is named: the input is untrusted.
_MAX_YAML_DEPTH = 64
_MAX_INCLUDE_DEPTH = 32
_MAX_LIST = 100_000
_MAX_CONDITION = 2000
_ARCHES = {
    "amd64": "x86_64",
    "x86-64": "x86_64",
    "i386": "i686",
    "i486": "i686",
    "i586": "i686",
    "x86-32": "i686",
    "arm64": "aarch64",
    "ppc64el": "ppc64le",
}


class ProjectError(RuntimeError):
    """One sentence saying why the project, or the question, cannot be read."""


class _Refused(Exception):
    """A reason one file or condition cannot be read; the caller names it."""


def _is_directive(value) -> bool:
    return isinstance(value, dict) and bool(value) and all(key in _DIRECTIVES for key in value)


def _as_list(value) -> list:
    return value if isinstance(value, list) else []


def _mapping(value) -> dict:
    return value if isinstance(value, dict) else {}


def flat(value) -> list:
    """A composed list, with the directives nothing was composed under kept."""
    if _is_directive(value):
        return _as_list(value.get("(<)")) + _as_list(value.get("(=)")) + _as_list(value.get("(>)"))
    return _as_list(value)


def _onto(directives: dict, have):
    """A `(<)` `(>)` `(=)` mapping composed onto what is under it."""
    if isinstance(have, list):
        base = _as_list(directives["(=)"]) if "(=)" in directives else have
        joined = _as_list(directives.get("(<)")) + base + _as_list(directives.get("(>)"))
    elif _is_directive(have) and "(=)" not in directives:
        joined = dict(have)
        if "(<)" in directives:
            joined["(<)"] = _as_list(directives["(<)"]) + _as_list(have.get("(<)"))
        if "(>)" in directives:
            joined["(>)"] = _as_list(have.get("(>)")) + _as_list(directives["(>)"])
    else:
        return dict(directives)
    if len(joined if isinstance(joined, list) else flat(joined)) > _MAX_LIST:
        raise _Refused(f"composes a list of over {_MAX_LIST} entries")
    return joined


def composite(over: dict, under: dict) -> dict:
    """`over` composed onto `under` the way BuildStream's `_composite` does; neither is changed."""
    out = dict(under)
    for key, value in over.items():
        have = out.get(key)
        if _is_directive(value):
            out[key] = _onto(value, have) if key in out else value
        elif isinstance(value, dict):
            out[key] = composite(value, have if isinstance(have, dict) and not _is_directive(have) else {})
        else:
            out[key] = value
    return out


def _holds(op, left, right) -> bool:
    if isinstance(op, ast.Eq):
        return left == right
    if isinstance(op, ast.NotEq):
        return left != right
    if isinstance(op, (ast.In, ast.NotIn)):
        if isinstance(right, list):
            return (left in right) == isinstance(op, ast.In)
        if isinstance(right, str) and isinstance(left, str):
            return (left in right) == isinstance(op, ast.In)
    raise _Refused("uses a comparison this does not evaluate")


def _name_of(name: str, options: dict):
    named = {"true": True, "True": True, "false": False, "False": False, "none": None, "None": None}
    if name in named:
        return named[name]
    if name in options:
        return options[name]
    raise _Refused(f"names no option {name!r}")


def _value_of(node, options: dict):
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        return _name_of(node.id, options)
    if isinstance(node, (ast.List, ast.Tuple)):
        return [_value_of(item, options) for item in node.elts]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return not _value_of(node.operand, options)
    if isinstance(node, ast.BoolOp):
        join = all if isinstance(node.op, ast.And) else any
        return join(_value_of(item, options) for item in node.values)
    if isinstance(node, ast.Compare):
        left = _value_of(node.left, options)
        for op, comparator in zip(node.ops, node.comparators):
            right = _value_of(comparator, options)
            if not _holds(op, left, right):
                return False
            left = right
        return True
    raise _Refused("is more than comparisons of options")


def evaluate(expression: str, options: dict) -> bool:
    """A `(?)` condition over the options, by walking its syntax tree; raises when it cannot."""
    if len(expression) > _MAX_CONDITION:
        raise _Refused(f"is over {_MAX_CONDITION} characters")
    try:
        return bool(_value_of(ast.parse(expression.strip(), mode="eval").body, options))
    except (SyntaxError, ValueError, TypeError, RecursionError, MemoryError) as error:
        raise _Refused(f"cannot be evaluated ({type(error).__name__})") from error


def _unsafe_yaml(text: str) -> Optional[str]:
    """Anchors expand without bound (BuildStream refuses them too) and deep nesting overflows a reader."""
    import yaml

    depth = 0
    for event in yaml.parse(text, Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader)):
        if getattr(event, "anchor", None) is not None:
            return "uses a YAML anchor, which BuildStream refuses"
        if isinstance(event, (yaml.SequenceStartEvent, yaml.MappingStartEvent)):
            depth += 1
            if depth > _MAX_YAML_DEPTH:
                return f"is nested more than {_MAX_YAML_DEPTH} deep"
        elif isinstance(event, (yaml.SequenceEndEvent, yaml.MappingEndEvent)):
            depth -= 1
    return None


def _one_of(name: str, value: str, allowed: list) -> str:
    if allowed and value not in allowed:
        raise ProjectError(f"--option {name}: {value!r} is not one of {', '.join(allowed)}.")
    return value


def _option_value(name: str, spec: dict, given: Optional[str]):
    kind, allowed = spec.get("type"), [str(v) for v in _as_list(spec.get("values"))]
    if kind == "bool":
        if given is not None and given.lower() not in ("true", "false"):
            raise ProjectError(f"--option {name}: {given!r} is not True or False.")
        return str(spec.get("default") if given is None else given).lower() == "true"
    if kind in ("flags", "element-mask"):
        if given is None:
            return _as_list(spec.get("default"))
        return [_one_of(name, value, allowed) for value in given.split(",") if value]
    if given is not None:
        return _one_of(name, given, allowed)
    if kind == "arch":
        host = platform.machine().lower()
        host = _ARCHES.get(host, host)
        return next((v for v in allowed if _ARCHES.get(v.lower(), v.lower()) == host), host)
    return platform.system() if kind == "os" else spec.get("default")


def resolve_options(declared, overrides: dict) -> dict:
    """Each project option's value: `--option`, else its default; `arch` and `os` come from the host."""
    declared = _mapping(declared)
    unknown = sorted(set(overrides) - set(declared))
    if unknown:
        raise ProjectError(f"--option {unknown[0]}: project.conf declares no such option.")
    return {name: _option_value(name, _mapping(spec), overrides.get(name)) for name, spec in declared.items()}


class ProjectGraph:
    """`elements` {name: kind}, `edges` (predecessor, successor, type), `owners` {path: elements it keys}."""

    def __init__(self, root: str, overrides: Optional[dict] = None):
        self.root = os.path.abspath(root)
        self._real = os.path.realpath(self.root)
        self._problems: set = set()
        self._included: dict[str, tuple] = {}
        self._self_staging: dict[str, bool] = {}
        self.options: dict = {}
        if not os.path.isfile(os.path.join(self.root, "project.conf")):
            raise ProjectError(f"no project.conf in {self.root}: not a BuildStream project.")
        try:
            conf = self._load("project.conf")
        except _Refused as refused:
            raise ProjectError(f"project.conf {refused}.") from None
        self.options = resolve_options(conf.get("options"), overrides or {})
        self.conf_files = {"project.conf"}
        try:
            self._compose_node(conf, "project.conf", self.conf_files, ["project.conf"])
        except (_Refused, RecursionError) as refused:
            self._name("include", "project.conf", str(refused))
        tracer = _import_tool("tools.bst_native_build_tracer")
        self.element_path = os.path.normpath(tracer.element_path(self.root))
        if not self._inside(os.path.join(self.root, self.element_path)):
            raise ProjectError(f"element-path {self.element_path!r} leads outside the project.")
        # The shared reader assumes a `variables` mapping.
        extract = _import_tool("tools.bst_extract_run")
        declared = isinstance(conf.get("variables"), dict)
        self._kind_map = extract._read_bga_source_kind_map(self.root) if declared else None
        self.elements: dict[str, str] = {}
        self.owners: dict[str, set] = {}
        nodes = {}
        for name in tracer.discover_element_names(self.root):
            nodes[name] = self._element(name)
        if not nodes:
            raise ProjectError(f"no .bst files under {os.path.join(self.root, self.element_path)}.")
        self.edges: list[tuple] = []
        self._links = {
            n: str(_mapping(node.get("config")).get("target") or "")
            for n, node in nodes.items()
            if self.elements[n] == "link"
        }
        for name, node in nodes.items():
            self._edges_of(name, node)

    @property
    def unreadable(self) -> list[dict]:
        return [{"kind": k, "name": n, "reason": r} for k, n, r in sorted(self._problems)]

    @property
    def population(self) -> list[str]:
        """Every element that builds or assembles: a junction or a link does neither."""
        return sorted(n for n, kind in self.elements.items() if kind not in _UNBUILT_KINDS)

    def _name(self, kind: str, name: str, reason: str) -> None:
        self._problems.add((kind, name, reason))

    def _inside(self, path: str) -> bool:
        if "\0" in path:  # no filesystem has it, and `realpath` raises on it
            return False
        real = os.path.realpath(path)
        return real == self._real or real.startswith(self._real + os.sep)

    def _load(self, rel: str) -> dict:
        import yaml

        path = os.path.join(self.root, rel)
        if not self._inside(path):
            raise _Refused("leads outside the project")
        if not os.path.isfile(path):
            raise _Refused("is not a file here")
        try:
            with open(path, encoding="utf-8") as handle:
                reason = _unsafe_yaml(handle.read())
            data = None if reason else _import_tool("tools.bst_native_build_tracer").read_element_yaml(path)
        except (OSError, ValueError, TypeError, RecursionError, yaml.YAMLError) as error:
            raise _Refused(f"is not readable YAML ({type(error).__name__})") from error
        if data is None:
            raise _Refused(reason or "is not readable YAML")
        return data

    def _conditions(self, node):
        """Every true `(?)` branch composed onto its mapping; one that cannot be evaluated is taken and named."""
        if isinstance(node, list):
            return [self._conditions(item) for item in node]
        if not isinstance(node, dict):
            return node
        while "(?)" in node:
            node = dict(node)
            for branch in _as_list(node.pop("(?)")):
                for expression, value in branch.items() if isinstance(branch, dict) else ():
                    try:
                        held = evaluate(str(expression), self.options)
                    except _Refused as refused:
                        self._name("condition", str(expression)[:200], str(refused))
                        held = True
                    if held and isinstance(value, dict):
                        node = composite(value, node)
        return {key: self._conditions(value) for key, value in node.items()}

    def _includes(self, node, where: str, files: set, stack: list):
        """Each `(@)` composed under its mapping, later files over earlier ones, the mapping over all."""
        if isinstance(node, list):
            return [self._includes(item, where, files, stack) for item in node]
        if not isinstance(node, dict):
            return node
        if "(@)" in node:
            node = dict(node)
            wanted = node.pop("(@)")
            for include in reversed(wanted if isinstance(wanted, list) else [wanted]):
                node = composite(node, self._include(str(include), where, files, stack))
        return {key: self._includes(value, where, files, stack) for key, value in node.items()}

    def _include(self, include: str, where: str, files: set, stack: list) -> dict:
        if ":" in include:
            junction, _, rest = include.partition(":")
            files.add(os.path.normpath(os.path.join(self.element_path, junction)))
            if not self._stages_self(junction):
                self._name("include", include, f"behind a junction, not read (included by {where})")
                return {}
            include = rest
        rel = os.path.normpath(include)
        files.add(rel)
        if rel in stack or len(stack) > _MAX_INCLUDE_DEPTH:
            why = "includes itself" if rel in stack else f"includes over {_MAX_INCLUDE_DEPTH} deep"
            self._name("include", rel, f"{why} (from {where})")
            return {}
        if rel not in self._included:
            found = {rel}
            try:
                node = self._compose_node(self._load(rel), rel, found, [*stack, rel])
            except _Refused as refused:
                self._name("include", rel, f"{refused} (included by {where})")
                node = {}
            self._included[rel] = (node, found)
        node, found = self._included[rel]
        files.update(found)
        return node

    def _compose_node(self, raw: dict, where: str, files: set, stack: list) -> dict:
        return _mapping(self._includes(self._conditions(raw), where, files, stack))

    def _compose(self, rel: str, files: set) -> dict:
        try:
            return self._compose_node(self._load(rel), rel, files, [rel])
        except (_Refused, RecursionError) as refused:
            self._name("element", rel, str(refused) or "is too deeply nested")
            return {}

    def _stages_self(self, junction: str) -> bool:
        """Whether a junction's `local` sources put this project's element files at the same place inside it."""
        if junction not in self._self_staging:
            self._self_staging[junction] = False  # a junction that includes from itself reads as not staging
            rel = os.path.join(self.element_path, junction)
            node = self._compose(rel, set()) if os.path.isfile(os.path.join(self.root, rel)) else {}
            for source in flat(node.get("sources")):
                if not isinstance(source, dict) or source.get("kind") != "local":
                    continue
                path = os.path.normpath(str(source.get("path") or "."))
                if path in (".", self.element_path) or self.element_path.startswith(path + os.sep):
                    inside = os.path.relpath(self.element_path, path)
                    staged = os.path.normpath(os.path.join(str(source.get("directory") or "."), inside))
                    if staged == self.element_path:
                        self._self_staging[junction] = True
        return self._self_staging[junction]

    def _own(self, path: str, name: str) -> None:
        """A path, and what it is a symlink to, keys `name`; "" is the whole project."""
        path = os.path.normpath(path)
        if "\0" in path:
            return
        real = os.path.realpath(os.path.join(self.root, path))
        for found in {path, os.path.relpath(real, self._real) if self._inside(real) else path}:
            self.owners.setdefault("" if found == "." else found, set()).add(name)

    def _element(self, name: str) -> dict:
        rel = os.path.join(self.element_path, name)
        files = {rel}
        node = self._compose(rel, files)
        kind = node.get("kind")
        kind = kind if isinstance(kind, str) else "unknown"
        self.elements[name] = kind
        stanzas = []
        for source in flat(node.get("sources")):
            if not isinstance(source, dict) or not isinstance(source.get("kind"), str):
                continue
            if keying_of(source["kind"], self._kind_map) != "content":
                continue
            if "\0" in str(source.get("path")):
                self._name("source", name, "its path holds a NUL byte")
                continue
            stanzas.append(source)
        resources, complaints = resources_from_element({"sources": stanzas}, self._kind_map)
        linked, notes = _import_tool("tools.bst_extract_run")._resolve_symlinked(self.root, resources)
        for reason in complaints + notes:
            self._name("source", name, reason)
        # A junction stages what its consumers build against; only one that stages this project is left to the
        # elements' own paths.
        if kind != "junction" or not self._stages_self(name):
            files.update(r["identity"] for r in resources + linked)
        for path in files:
            self._own(path, name)
        return node

    def _edges_of(self, name: str, node: dict) -> None:
        for key, default in _DEPENDS:
            for entry in flat(node.get(key)):
                junction, filenames, how = None, entry, default
                if isinstance(entry, dict):
                    junction, filenames = entry.get("junction"), entry.get("filename")
                    how = {"build": "build", "runtime": "runtime", "all": "build"}.get(str(entry.get("type")), default)
                for filename in filenames if isinstance(filenames, list) else [filenames]:
                    ref = f"{junction}:{filename}" if junction else str(filename)
                    self._depend(name, ref, how)
        if self._links.get(name):
            self._depend(name, self._links[name], "runtime")
        if self.elements[name] == "junction":
            for target in _mapping(_mapping(node.get("config")).get("overrides")).values():
                self._depend(name, str(target), "runtime")

    def _depend(self, consumer: str, ref: str, how: str, seen: frozenset = frozenset()) -> None:
        """`x.bst:y` keys the consumer by x, and by this project's y when x stages this project."""
        head, _, rest = ref.partition(":")
        if head not in self.elements:
            self._name("dependency", ref, f"is not an element here (needed by {consumer})")
            return
        self.edges.append((head, consumer, how))
        if rest and head not in seen and self._stages_self(self._links.get(head) or head):
            self._depend(consumer, rest, how, seen | {head})

    def closure(self, targets: list) -> set:
        """The targets and everything they depend on, over every edge."""
        below: dict[str, list] = {}
        for predecessor, successor, _ in self.edges:
            below.setdefault(successor, []).append(predecessor)
        seen: set = set()
        stack = list(targets)
        while stack:
            name = stack.pop()
            if name not in seen:
                seen.add(name)
                stack.extend(below.get(name, ()))
        return seen
