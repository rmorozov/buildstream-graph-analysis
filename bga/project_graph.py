"""`UX-1800`: a BuildStream project's graph and key files, read from its `.bst` files.

No `bst`, no plugins: true `(?)` branches, then `(@)` under the node, then `(<)` `(>)` `(=)`, as BuildStream
composites them. The YAML and its conditions are untrusted: nothing is `eval`ed, and what cannot be read is
named in `unreadable`.
"""

import ast
import os
import platform
from typing import Optional

from .sources import keying_of, resource_of_source, resources_from_element
from .tools_dispatch import _import_tool

_DIRECTIVES = frozenset({"(<)", "(>)", "(=)"})
UNBUILT_KINDS = frozenset({"junction", "link"})
_DEPENDS = (("depends", "all"), ("build-depends", "build"), ("runtime-depends", "runtime"))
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


def printable(text: str) -> str:
    """A name or condition from the project, with nothing a terminal would act on."""
    return "".join(c if c.isprintable() else repr(c)[1:-1] for c in text)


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


def _reach(neighbours: dict, start) -> set:
    """`start` and every name reached from it."""
    seen: set = set()
    stack = list(start)
    while stack:
        name = stack.pop()
        if name not in seen:
            seen.add(name)
            stack.extend(neighbours.get(name, ()))
    return seen


#: What `_declared_options` reads aside.
_MEMOS = ("_problems", "_included", "_self_staging", "_junctions", "_junction_options")


class ProjectGraph:
    """`elements` {name: kind}, `edges` (predecessor, successor, type), `owners` {path: elements it keys}."""

    def __init__(self, root: str, overrides: Optional[dict] = None, _under: Optional[dict] = None):
        """`_under` is the options a junction reads this same project under, already resolved."""
        self._nested = _under is not None
        self.root = os.path.abspath(root)
        self._real = os.path.realpath(self.root)
        self._problems: set = set()
        self._included: dict[tuple, tuple] = {}
        self._self_staging: dict[str, bool] = {}
        self.options: dict = {}
        if not os.path.isfile(os.path.join(self.root, "project.conf")):
            raise ProjectError(f"no project.conf in {self.root}: not a BuildStream project.")
        try:
            conf = self._load("project.conf")
        except _Refused as refused:
            raise ProjectError(f"project.conf {refused}.") from None
        # BuildStream reads `element-path` before any include, and its default is the project's root.
        declared_path = conf.get("element-path")
        if declared_path is not None and not isinstance(declared_path, str):
            raise ProjectError("element-path in project.conf is not a directory name.")
        self.element_path = os.path.normpath(declared_path or ".")
        if not self._inside(os.path.join(self.root, self.element_path)):
            raise ProjectError(f"element-path {self.element_path!r} leads outside the project.")
        self._junctions: dict[str, dict] = {}
        self._junction_options: dict[str, dict] = {}
        self._exported: dict = {}
        declared = self._declared_options(conf, "project.conf")
        self.options = resolve_options(declared, overrides or {}) if _under is None else _under
        self.host_options = {name for name, spec in declared.items() if _mapping(spec).get("type") in ("arch", "os")}
        # What `%{...}` in a junction's `config: options:` can name: the options this project exports.
        self._exported = {
            str(spec["variable"]): self.options[name]
            for name, spec in declared.items()
            if isinstance(spec, dict) and "variable" in spec and name in self.options
        }
        included = {"project.conf"}
        composed: dict = conf
        try:
            composed = self._compose_node(conf, "project.conf", included, ["project.conf"])
        except (_Refused, RecursionError) as refused:
            self._name("include", "project.conf", str(refused))
        self.conf_files = {alias for path in included for alias in self._aliases(path)}
        self.variables = _mapping(composed.get("variables"))
        self.url_aliases = {str(k): v for k, v in _mapping(composed.get("aliases")).items() if isinstance(v, str)}
        self._kind_map = _import_tool("tools.bst_extract_run").parse_source_kind_map(
            self.variables.get("bga-source-kinds"), os.path.join(self.root, "project.conf")
        )
        self.elements: dict[str, str] = {}
        self.sources: dict[str, list] = {}  # {element: its `sources:`, includes and conditions composed}
        self.repositories: dict[str, str] = {}  # {element: the url its first fetched source names}
        self.owners: dict[str, set] = {}
        nodes = {name: self._element(name) for name in self._element_names()}
        if not nodes:
            raise ProjectError(f"no .bst files under {os.path.join(self.root, self.element_path)}.")
        self.edges: list[tuple] = []
        self.runtime: set = set()  # (predecessor, successor) of every edge with a runtime half
        self._links = {
            n: str(_mapping(node.get("config")).get("target") or "")
            for n, node in nodes.items()
            if self.elements[n] == "link"
        }
        self._referenced: dict[str, set] = {}  # junction: {(consumer, element behind it)}
        self._read_edges(nodes)
        self.plugin_paths = self._plugin_paths(composed)

    def _read_edges(self, nodes: dict) -> None:
        for name, node in nodes.items():
            self._edges_of(name, node)
        for junction, refs in self._referenced.items():
            self._own_referenced(junction, refs)

    @property
    def unreadable(self) -> list[dict]:
        return [{"kind": k, "name": n, "reason": r} for k, n, r in sorted(self._problems)]

    @property
    def population(self) -> list[str]:
        """Every element that builds or assembles: a junction or a link does neither."""
        return sorted(n for n, kind in self.elements.items() if kind not in UNBUILT_KINDS)

    def fed_by(self, files) -> set:
        """The elements a changed file feeds, by the file itself or a directory above it."""
        hit: set = set()
        for path in files:
            while True:
                hit.update(self.owners.get(path, ()))
                if not path:
                    break
                path = path.rpartition("/")[0]
        return hit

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

    def _conditions(self, node, options: dict):
        """Every true `(?)` branch composed onto its mapping; one that cannot be evaluated is taken and named."""
        if isinstance(node, list):
            return [self._conditions(item, options) for item in node]
        if not isinstance(node, dict):
            return node
        while "(?)" in node:
            node = dict(node)
            for branch in _as_list(node.pop("(?)")):
                for expression, value in branch.items() if isinstance(branch, dict) else ():
                    try:
                        held = evaluate(str(expression), options)
                    except _Refused as refused:
                        self._name("condition", str(expression)[:200], str(refused))
                        held = True
                    if held and isinstance(value, dict):
                        node = composite(value, node)
        return {key: self._conditions(value, options) for key, value in node.items()}

    def _includes(self, node, where: str, files: set, stack: list, through: Optional[str] = None):
        """Each `(@)` composed under its mapping, later files over earlier ones, the mapping over all."""
        if isinstance(node, list):
            return [self._includes(item, where, files, stack, through) for item in node]
        if not isinstance(node, dict):
            return node
        if "(@)" in node:
            node = dict(node)
            wanted = node.pop("(@)")
            for include in reversed(wanted if isinstance(wanted, list) else [wanted]):
                if isinstance(include, str):
                    node = composite(node, self._include(include, where, files, stack, through))
                else:
                    self._name("include", str(include)[:200], f"is not a file name (included by {where})")
        return {key: self._includes(value, where, files, stack, through) for key, value in node.items()}

    def _include(self, include: str, where: str, files: set, stack: list, through: Optional[str]) -> dict:
        """One included file; `through` is the junction whose project the including file belongs to."""
        junction, colon, rest = include.partition(":")
        if through is not None:
            if colon:
                self._name("include", include, f"behind a second junction, not read (included by {where})")
                return {}
            junction, rest, colon = through, include, ":"
        rel, inner = include, None
        if colon:
            files.add(os.path.normpath(os.path.join(self.element_path, junction)))
            if self._stages_self(junction):
                rel, inner = rest, junction
            else:
                rel, patches = self._through(junction, rest)
                if rel is None:
                    self._name("include", f"{junction}:{rest}", f"behind a junction, not read (included by {where})")
                    return {}
                inner = junction
                files.update(patches)
        rel = os.path.normpath(rel)
        files.add(rel)
        if rel in stack or len(stack) > _MAX_INCLUDE_DEPTH:
            why = "includes itself" if rel in stack else f"includes over {_MAX_INCLUDE_DEPTH} deep"
            self._name("include", rel, f"{why} (from {where})")
            return {}
        if (inner, rel) not in self._included:
            found = {rel}
            try:
                node = self._compose_node(self._load(rel), rel, found, [*stack, rel], inner)
            except _Refused as refused:
                self._name("include", rel, f"{refused} (included by {where})")
                node = {}
            self._included[inner, rel] = (node, found)
        node, found = self._included[inner, rel]
        files.update(found)
        return node

    def _compose_node(self, raw: dict, where: str, files: set, stack: list, through: Optional[str] = None) -> dict:
        options = self.options if through is None else self._options_of(through)
        return _mapping(self._includes(self._conditions(raw, options), where, files, stack, through))

    def _declared_options(self, conf: dict, rel: str, through: Optional[str] = None) -> dict:
        """A project's `options:`, its includes composed: BuildStream refuses one under a `(?)`."""
        kept = {name: getattr(self, name) for name in _MEMOS}
        for name, memo in kept.items():  # what is read before the options are known is read again
            setattr(self, name, memo.copy())
        try:
            plain = {key: value for key, value in conf.items() if key != "(?)"}
            return _mapping(_mapping(self._includes(plain, rel, set(), [rel], through)).get("options"))
        except (_Refused, RecursionError):
            return _mapping(conf.get("options"))
        finally:
            for name, memo in kept.items():
                setattr(self, name, memo)

    def _compose(self, rel: str, files: set) -> dict:
        try:
            return self._compose_node(self._load(rel), rel, files, [rel])
        except (_Refused, RecursionError) as refused:
            self._name("element", rel, str(refused) or "is too deeply nested")
            return {}

    def _junction_node(self, junction: str) -> dict:
        """A junction element, composed; empty while it is being composed, so it cannot include itself."""
        if junction not in self._junctions:
            self._junctions[junction] = {}
            rel = os.path.normpath(os.path.join(self.element_path, junction))
            if os.path.isfile(os.path.join(self.root, rel)):
                self._junctions[junction] = self._compose(rel, set())
        return self._junctions[junction]

    def _junction_sources(self, junction: str) -> list:
        return [s for s in flat(self._junction_node(junction).get("sources")) if isinstance(s, dict)]

    def _passed(self, value) -> Optional[str]:
        """A `config: options:` value as text, or None where it takes a variable this cannot resolve."""
        if isinstance(value, list):
            value = ",".join(map(str, value))
        value = str(value)
        name = value[2:-1] if value.startswith("%{") and value.endswith("}") else None
        if name in self._exported:
            value = self._exported[name]
            value = ",".join(map(str, value)) if isinstance(value, list) else str(value)
        return None if "%{" in value else value

    def _options_of(self, junction: str) -> dict:
        """The options a junction's files are read under: that project's defaults, then `config: options:`."""
        if junction not in self._junction_options:
            self._junction_options[junction] = {}
            conf = "project.conf" if self._stages_self(junction) else self._through(junction, "project.conf")[0]
            declared: dict = {}
            if conf:
                try:
                    declared = self._declared_options(self._load(conf), conf, junction)
                except _Refused as refused:
                    self._name("include", conf, f"{refused} (the project of {junction})")
            given = _mapping(_mapping(self._junction_node(junction).get("config")).get("options"))
            resolved = self._junction_options[junction]
            for name, spec in declared.items():
                value = self._passed(given[name]) if name in given else None
                if name in given and value is None:
                    continue  # unresolved: a condition naming it takes its branch and is named
                try:
                    resolved[name] = _option_value(name, _mapping(spec), value)
                except ProjectError:
                    continue
        return self._junction_options[junction]

    def _behind_links(self, ref: str) -> list:
        """The elements here a reference to a junction goes through: each `link`, then the junction."""
        seen: list = []
        while ref and len(seen) <= _MAX_INCLUDE_DEPTH:
            head, _, rest = ref.partition(":")
            if head not in self.elements:
                break
            seen.append(head)
            if head in self._links:
                target = self._links[head]
                ref = f"{target}:{rest}" if target and rest else target
            else:
                ref = rest if self._stages_self(head) else ""
        return seen

    def _whole(self, ref: str) -> set:
        """Every source path of a self-staging junction `ref` takes as a project, or reads under other options."""
        seen = self._behind_links(ref)
        return {
            str(source.get("path"))
            for junction in seen
            if self._stages_self(junction) and (junction == seen[-1] or not self._same_options(junction))
            for source in self._junction_sources(junction)
        }

    def _through(self, junction: str, rest: str) -> tuple[Optional[str], list]:
        """Where a junction's `local` sources put its file `rest`, and the patches it applies over them."""
        rest, found = os.path.normpath(os.path.join(self._subpath(junction), rest)), None
        sources = self._junction_sources(junction)
        for source in sources:
            directory = os.path.normpath(str(source.get("directory") or "."))
            if source.get("kind") != "local" or not (directory == "." or rest.startswith(directory + os.sep)):
                continue
            path = os.path.normpath(str(source.get("path") or "."))
            if self._staged_at(source) != rest:  # else the source is the file itself
                path = os.path.normpath(os.path.join(path, os.path.relpath(rest, directory)))
            if "\0" not in path and os.path.isfile(os.path.join(self.root, path)):
                found = path  # a later source is staged over an earlier one
        patches = [str(s["path"]) for s in sources if s.get("kind") in ("patch", "patch_queue") and "path" in s]
        return found, patches

    def _element_names(self) -> list[str]:
        """Every `.bst` under `element-path`; a project nested under the root is not this one's."""
        top = os.path.normpath(os.path.join(self.root, self.element_path))
        names = []
        for directory, below, files in os.walk(top):
            if self.element_path == ".":
                below[:] = [
                    d
                    for d in below
                    if not d.startswith(".") and not os.path.isfile(os.path.join(directory, d, "project.conf"))
                ]
            names += [
                os.path.relpath(os.path.join(directory, f), top).replace(os.sep, "/")
                for f in files
                if f.endswith(".bst")
            ]
        return sorted(names)

    def _plugin_paths(self, composed: dict) -> dict:
        """Paths whose change can move any key, each with the reason: local plugins and plugin junctions."""
        paths: dict[str, str] = {}
        for plugin in flat(composed.get("plugins")):
            if not isinstance(plugin, dict):
                continue
            if plugin.get("origin") == "local" and isinstance(plugin.get("path"), str):
                found, why = {plugin["path"]}, "a local plugin"
            elif plugin.get("origin") == "junction":
                name = str(plugin.get("junction"))
                junctions = self._behind_links(name)
                found = {os.path.join(self.element_path, junction) for junction in junctions}
                found |= {path for path, names in self.owners.items() if names.intersection(junctions)}
                found |= self._whole(name)
                why = "a plugin junction"
            else:
                continue
            for path in found:
                for alias in self._aliases(path):
                    paths[alias or "."] = why
        return paths

    def _aliases(self, rel: str) -> set:
        """A path, every symlink met on the way to it, and what it resolves to; all relative to the root."""
        start = os.path.normpath(rel or ".")
        if "\0" in start:
            return set()
        found, pending, followed = {start}, [start], set()
        while pending:
            parts = pending.pop().split(os.sep)
            for i in range(1, len(parts) + 1):
                head = os.path.join(*parts[:i])
                link = os.path.join(self.root, head)
                if head in followed or not os.path.islink(link):
                    continue
                followed.add(head)
                target = os.readlink(link)
                if os.path.isabs(target):
                    target = os.path.relpath(target, self.root)
                else:
                    target = os.path.normpath(os.path.join(os.path.dirname(head), target))
                if target.split(os.sep)[0] != "..":
                    pending.append(os.path.normpath(os.path.join(target, *parts[i:])))
                    found.update((head, pending[-1]))
                break
        if self._inside(os.path.join(self.root, start)):
            found.add(os.path.relpath(os.path.realpath(os.path.join(self.root, start)), self._real))
        return found

    def _staged_at(self, source: dict) -> str:
        """Where a `local` source puts its path: a file by its name, a directory's content as it is."""
        path = os.path.normpath(str(source.get("path") or "."))
        name = os.path.basename(path) if self._has_path(path) and os.path.isfile(os.path.join(self.root, path)) else "."
        return os.path.normpath(os.path.join(str(source.get("directory") or "."), name))

    def _subpath(self, junction: str) -> str:
        """Where in a junction's sources its project is: `config: path:`."""
        return os.path.normpath(str(_mapping(self._junction_node(junction).get("config")).get("path") or "."))

    def _stages_self(self, junction: str) -> bool:
        """Whether a junction is this project: every source `local` and staged where it is here."""
        if junction not in self._self_staging:
            self._self_staging[junction] = False  # a junction that includes from itself reads as not staging
            sources = self._junction_sources(junction)
            paths = {os.path.normpath(str(source.get("path") or ".")) for source in sources}
            above = {".", self.element_path}
            above.update(self.element_path[:i] for i, c in enumerate(self.element_path) if c == os.sep)
            self._self_staging[junction] = (
                all(
                    s.get("kind") == "local" and self._staged_at(s) == os.path.normpath(str(s.get("path")))
                    for s in sources
                )
                and bool(paths & above)
                and self._subpath(junction) == "."
            )
        return self._self_staging[junction]

    def _same_options(self, junction: str) -> bool:
        return self._options_of(junction) == self.options

    def _own_referenced(self, junction: str, refs: set) -> None:
        """This project under a junction's own options: each consumer follows the elements its references reach there,
        and owns the paths they take only there."""
        inner = ProjectGraph(self.root, _under=self._options_of(junction))
        for consumer, ref in refs:
            inner._depend(f"{junction}:{consumer}", ref, "build")
        self._problems |= inner._problems
        inner_below, below, above = inner._neighbours()[0], *self._neighbours()
        for consumer in sorted({consumer for consumer, _ in refs}):
            named = set(inner_below.get(f"{junction}:{consumer}", ()))
            reached = _reach(inner_below, named)
            here = reached & set(self.elements) - _reach(above, [consumer])  # so the graph stays acyclic
            for followed in (named & here, here):  # what the named elements reach here needs no edge of its own
                for name in sorted(followed - _reach(below, [consumer])):
                    self.edges.append((name, consumer, "build"))
                    below.setdefault(consumer, []).append(name)
                    above.setdefault(name, []).append(consumer)
            covered = _reach(below, [consumer]) & reached
            for path, names in inner.owners.items():
                if names & reached and not self.owners.get(path, set()) & covered:
                    self.owners.setdefault(path, set()).add(consumer)

    def _has_path(self, path) -> bool:
        if not isinstance(path, str) or "\0" in path or os.path.normpath(path) == ".":
            return False
        return self._inside(os.path.join(self.root, path)) and os.path.lexists(os.path.join(self.root, path))

    def _own(self, path: str, name: str) -> None:
        """A path, and every symlink on the way to it, keys `name`; "" is the whole project."""
        for found in self._aliases(path):
            self.owners.setdefault("" if found == "." else found, set()).add(name)

    def _element(self, name: str) -> dict:
        rel = os.path.normpath(os.path.join(self.element_path, name))
        files = {rel}
        node = self._compose(rel, files)
        kind = node.get("kind")
        kind = kind if isinstance(kind, str) else "unknown"
        self.elements[name] = kind
        self.sources[name] = [source for source in flat(node.get("sources")) if isinstance(source, dict)]
        stanzas = []
        for source in flat(node.get("sources")):
            if not isinstance(source, dict) or not isinstance(source.get("kind"), str):
                continue
            if isinstance(source.get("url"), str) and (fetched := resource_of_source(source, self._kind_map)[0]):
                self.repositories.setdefault(name, fetched["identity"])  # a later one is a submodule or a vendored part
            keying = keying_of(source["kind"], self._kind_map)
            if keying == "unknown" and self._has_path(source.get("path")):  # upper bound: it may read that path
                source, keying = {**source, "kind": "local"}, "content"
            if keying != "content":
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
        # elements' own paths, and a junction in it under other options again is not.
        if kind != "junction" or not self._stages_self(name) or (self._nested and not self._same_options(name)):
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
                    how = {"build": "build", "runtime": "runtime", "all": "all"}.get(str(entry.get("type")), default)
                for filename in filenames if isinstance(filenames, list) else [filenames]:
                    ref = f"{junction}:{filename}" if junction else str(filename)
                    self._depend(name, ref, how)
        if self._links.get(name):
            self._depend(name, self._links[name], "runtime")
        if self.elements[name] == "junction":
            for target in _mapping(_mapping(node.get("config")).get("overrides")).values():
                self._depend(name, str(target), "runtime")
                for path in self._whole(str(target)):
                    self._own(path, name)

    def _depend(self, consumer: str, ref: str, how: str, trail: tuple = ()) -> None:
        """`x.bst:y` keys the consumer by x, by what x links to, and by this project's y when x stages this project."""
        head, _, rest = ref.partition(":")
        if head not in self.elements:
            self._name("dependency", ref, f"is not an element here (needed by {consumer})")
            return
        if ref in trail or len(trail) > _MAX_INCLUDE_DEPTH:
            self._name("dependency", trail[0], f"its links lead to no end (needed by {consumer})")
            return
        self.edges.append((head, consumer, "runtime" if how == "runtime" else "build"))
        if how != "build":
            self.runtime.add((head, consumer))
        if not rest:
            return
        if self._links.get(head):
            self._depend(consumer, f"{self._links[head]}:{rest}", how, (*trail, ref))
        elif self._stages_self(head):
            if self._same_options(head):
                self._depend(consumer, rest, how, (*trail, ref))
            elif not self._nested:  # nested, the junction owns its sources
                self._referenced.setdefault(head, set()).add((consumer, rest))

    def _neighbours(self) -> tuple[dict, dict]:
        """`{element: what it depends on}` and `{element: what depends on it}`, over every edge."""
        below: dict[str, list] = {}
        above: dict[str, list] = {}
        for predecessor, successor, _ in self.edges:
            below.setdefault(successor, []).append(predecessor)
            above.setdefault(predecessor, []).append(successor)
        return below, above

    def closure(self, targets: list) -> set:
        """The targets and everything they depend on, over every edge."""
        return _reach(self._neighbours()[0], targets)
