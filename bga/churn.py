"""`UX-1800`: `churn/v1`, how often each element's cache key changes, replayed from the project's git log.

Today's graph applied to the window: a changed file keys the elements it feeds, and a commit re-keys the
union of their trigger sets. An upper bound per file: a comment-only edit counts.
"""

import os
import re
import subprocess
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from .blast import declared_default_targets
from .coupling import couplings, render_couplings
from .graph.edg import _popcount, compute_rekeyed
from .ingest.models import DependencyEdge, Element, Graph
from .plural import plural
from .project_graph import ProjectError, ProjectGraph, printable
from .rebuild_cost import rebuild_cost, render_classes, render_cost

SCHEMA = "churn/v1"
GRAPH_CONVENTION = "today's graph, read from the .bst files"
UPPER_BOUND = "An upper bound per file: a comment-only edit counts."
WINDOW_DAYS = 365
MAX_FILES = 400  # over this a commit is tree-wide, set apart in a history
_DAY_S = 86400
_REFS = ("project.refs", "junction.refs")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}([T ].*)?$")
_TOP = 10


@dataclass
class Churn:
    """The document, and per landing its re-keyed mask: `closure.members(mask)` names it."""

    document: dict
    masks: list
    closure: object
    replay: Optional["Replay"] = None
    judged: Optional[list] = None  # a history's replayed commits, each `(commit, files)`


class _NoGit(ProjectError):
    """git did not start, which says nothing about the directory."""


def _git(project: str, *args: str) -> str:
    # The repository is untrusted: no fsmonitor hook and no signature program it configures.
    command = ["git", "-C", project, "-c", "core.fsmonitor=false", "-c", "log.showSignature=false", *args]
    try:
        done = subprocess.run(command, capture_output=True)
    except OSError as error:
        raise _NoGit(f"git cannot be run ({error.strerror}).") from error
    if done.returncode != 0:
        said = done.stderr.decode("utf-8", "replace").strip().splitlines()
        raise ProjectError(f"git {args[0]}: {said[0] if said else done.returncode}")
    return done.stdout.decode("utf-8", "surrogateescape")


def _commit(project: str, rev: str) -> Optional[str]:
    """The commit a revision names, or None; a leading `-` is never handed to git as one."""
    if rev.startswith("-"):
        return None
    try:
        return _git(project, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{rev}^{{commit}}").strip()
    except ProjectError:
        return None


def _checkout(project: str) -> str:
    """HEAD's commit, refusing a directory that is no project or has no git history to read."""
    if not os.path.isfile(os.path.join(project, "project.conf")):
        raise ProjectError(f"no project.conf in {project}: not a BuildStream project.")
    try:
        _git(project, "rev-parse", "--show-toplevel")
    except _NoGit:
        raise
    except ProjectError as error:
        raise ProjectError(f"{project} is not inside a git checkout ({error}).") from None
    head = _commit(project, "HEAD")
    if head is None:
        raise ProjectError(f"{project} has no commit yet.")
    return head


def _iso(stamp: float) -> str:
    return datetime.fromtimestamp(stamp, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _committed(project: str, commit: str) -> int:
    return int(_git(project, "log", "-1", "--format=%ct", commit, "--").strip())


def _window(project: str, since: Optional[str], head_time: int) -> tuple[list, dict, int]:
    """The git arguments for the window, how it was resolved, and the instant it opens."""
    if since is None:
        at, source = head_time - WINDOW_DAYS * _DAY_S, "default"
    elif _DATE.match(since):
        try:
            when = datetime.fromisoformat(since.replace("Z", "+00:00"))
        except ValueError:
            raise ProjectError(f"--since {since!r} is not a date this calendar has.") from None
        at, source = int((when if when.tzinfo else when.replace(tzinfo=timezone.utc)).timestamp()), "date"
    else:
        commit = _commit(project, since)
        if commit is None:
            raise ProjectError(f"--since {since!r} is neither a date (YYYY-MM-DD) nor a commit here.")
        at = _committed(project, commit)
        return [f"{commit}..HEAD"], {"since": _iso(at), "from": "revision", "since_commit": commit}, at
    at = max(at, 0)
    return [*_by_date(project, at), "HEAD"], {"since": _iso(at), "from": source}, at


def _by_date(project: str, at: int) -> list:
    """The date filter git has for this; `--since` would stop the walk at the first older commit."""
    option = f"--since-as-filter=@{at} +0000"
    try:
        _git(project, "rev-list", "-n", "1", option, "HEAD", "--")
    except ProjectError:  # git before 2.37: `history` filters the log by date itself
        return []
    return [option]


def _read_log(project: str, window: list) -> list[tuple]:
    """`(commit, committed, files)` for each non-merge commit; files are relative to the project."""
    out = _git(
        project,
        "log",
        "--no-merges",
        "--no-renames",
        "--name-only",
        "-z",
        "--relative",
        "--format=%x00%H%x00%ct",
        *window,
        "--",
    )
    return [(commit, int(stamp), files) for (commit, stamp), files in log_rows(out, 2)]


def log_rows(out: str, width: int) -> list[tuple]:
    """`(fields, files)` per commit of a `log --name-only -z` whose format puts a NUL before each of `width` fields."""
    tokens, at, rows = out.split("\0"), 0, []
    while at + width < len(tokens):  # "", the fields, then file names up to the next ""
        fields, at, files = tokens[at + 1 : at + 1 + width], at + 1 + width, []
        while at < len(tokens) and tokens[at]:
            files.append(tokens[at])
            at += 1
        if files:
            files[0] = files[0].removeprefix("\n")
        rows.append((fields, files))
    return rows


def _shallow_boundary(project: str) -> set:
    """The commits a shallow clone cut at, whose "changed files" are the whole tree."""
    if _git(project, "rev-parse", "--is-shallow-repository").strip() != "true":
        return set()
    path = os.path.join(project, _git(project, "rev-parse", "--git-path", "shallow").rstrip("\n"))
    with open(path, encoding="ascii") as handle:
        return set(handle.read().split())


def why_not_judged(files: list, project: ProjectGraph) -> Optional[str]:
    """Why a change set cannot be mapped to elements: it moves keys the files do not name."""
    if "project.conf" in files:
        return "project.conf"
    if project.conf_files.intersection(files):
        return "an include of project.conf"
    for name in files:
        if name in _REFS:
            return name
        plugin = next((why for path, why in project.plugin_paths.items() if _under(name, path)), None)
        if plugin:
            return plugin
    return None


def _under(name: str, path: str) -> bool:
    return path == "." or name == path or name.startswith(path + "/")


class Replay:
    """Today's project graph as masks: which elements a changed file set re-keys."""

    def __init__(self, project: ProjectGraph, targets: list):
        self.project = project
        kinds = project.elements
        edges = {(p, s, how) for p, s, how in project.edges}
        graph = Graph(
            elements=[Element(uid=name, element_kind=kind) for name, kind in sorted(kinds.items())],
            dependencies=[DependencyEdge(p, s, how) for p, s, how in sorted(edges)],
        )
        self.closure = compute_rekeyed(graph)
        cyclic = sorted(name for name in kinds if not self.closure.bit(name))
        if cyclic:
            raise ProjectError(f"the dependencies form a cycle through {cyclic[0]} ({len(cyclic)} elements in it).")
        self.targets, population = self._population(targets)
        self.population = sorted(population)
        self.mask = 0
        for name in self.population:
            self.mask |= self.closure.bit(name)

    def _population(self, targets: list) -> tuple[list, set]:
        everything = set(self.project.population)
        for target in targets:
            if target not in everything:
                why = "is a junction or link" if target in self.project.elements else "is not an element here"
                raise ProjectError(f"--target {target} {why}.")
        if not targets:
            try:
                declared = declared_default_targets(self.project.root)
            except AttributeError:  # `defaults:` is not a mapping
                declared = []
            targets = [t for t in declared if t in self.project.elements]
        if not targets:
            return [], everything
        population = self.project.closure(targets) & everything
        if not population:
            raise ProjectError("the default targets build no element: pass --target.")
        return sorted(targets), population

    def keyed(self, files: list) -> set:
        return self.project.fed_by(files)

    def reach(self, name: str) -> int:
        return _popcount(self.closure.bits(name) & self.mask)

    def rekeyed(self, hit: set) -> int:
        mask = 0
        for name in hit:
            mask |= self.closure.bits(name) | self.closure.bit(name)
        return mask & self.mask


def _head_of(project_dir: str, targets: list, options: dict) -> tuple[str, Replay, dict]:
    head = _checkout(project_dir)
    project = ProjectGraph(project_dir, options)
    replay = Replay(project, targets)
    inside = _git(project_dir, "rev-parse", "--show-prefix").strip().rstrip("/")
    document = {
        "schema": SCHEMA,
        "head": head,
        "graph": {
            "convention": GRAPH_CONVENTION,
            "path": inside or ".",
            "options": project.options,
            "targets": replay.targets,
            "element_count": len(replay.population),
        },
        "upper_bound": UPPER_BOUND,
        "unreadable": project.unreadable,
    }
    return head, replay, document


def _edited_through(replay: Replay, direct: Counter, judged: list) -> dict:
    """UX-2852: `{element: its most edited other file}`, where most of its commits left its own file alone.

    `judged` is each replayed commit's files, `direct` the commits that key each element."""
    root = replay.project.element_path
    own = {name: os.path.normpath(os.path.join(root, name)) for name in direct}
    edited = Counter(path for files in judged for path in files)
    in_its_own: Counter = Counter()
    found: dict[str, dict] = {}
    for path in sorted(edited):  # one entry per element: a directory's every owner by every file is gigabytes
        for name in replay.keyed([path]):
            if path == own.get(name):
                in_its_own[name] = edited[path]
            elif name not in found or edited[path] > found[name]["commits"]:
                found[name] = {"path": path, "commits": edited[path]}
    return {name: most for name, most in found.items() if in_its_own[name] * 2 < direct[name]}


def _element_rows(replay: Replay, direct: Counter, seen: Counter, judged: list) -> list[dict]:
    """One row per element of the population; `seen` counts each distinct re-keyed mask."""
    rekeyed_commits: Counter = Counter()
    for mask, times in seen.items():
        for name in replay.closure.members(mask):
            rekeyed_commits[name] += times
    through = _edited_through(replay, direct, judged)
    return [
        {
            "name": name,
            "kind": replay.project.elements[name],
            "direct_commits": direct[name],
            "rekeyed_commits": rekeyed_commits[name],
            "reach": replay.reach(name),
            "edited_through": through.get(name),
        }
        for name in replay.population
    ]


def history(
    project_dir: str,
    since: Optional[str] = None,
    targets=(),
    options: Optional[dict] = None,
    run_dir: Optional[str] = None,
) -> Churn:
    """Replay the window's non-merge commits over today's graph; `run_dir` prices them."""
    head, replay, document = _head_of(project_dir, list(targets), options or {})
    head_time = _committed(project_dir, head)
    window, resolved, opened = _window(project_dir, since, head_time)
    boundary = _shallow_boundary(project_dir)
    since_date = opened if resolved["from"] != "revision" else 0
    read = [row for row in _read_log(project_dir, window) if row[1] >= since_date]
    commits = [row for row in read if row[0] not in boundary]
    merged = _git(project_dir, "log", "--merges", "--format=%ct", *window, "--").split()
    merges = sum(int(stamp) >= since_date for stamp in merged)

    counts: Counter = Counter()
    reasons: Counter = Counter()
    direct: Counter = Counter()
    seen: Counter = Counter()  # distinct re-keyed masks, so each is decoded once
    landings, masks, judged = [], [], []
    gone: dict[str, bool] = {}
    half = (len(replay.population) + 1) // 2
    for commit, stamp, files in commits:
        reason = why_not_judged(files, replay.project)
        if reason is None and len(files) > MAX_FILES:
            reason = f"over {MAX_FILES} files"
        if reason:
            reasons[reason] += 1
            continue
        if not files:
            counts["outside_project"] += 1
            continue
        for path in files:
            if path not in gone:
                gone[path] = not os.path.lexists(os.path.join(replay.project.root, path))
        counts["touching_gone_paths"] += any(gone[path] for path in files)
        hit = replay.keyed(files)
        direct.update(hit)
        judged.append((commit, files))
        mask = replay.rekeyed(hit)
        if not mask:
            counts["keying_nothing"] += 1
            continue
        rekeyed = _popcount(mask)
        keyed = sorted(name for name in hit if replay.closure.bit(name) & replay.mask) or sorted(hit)
        landings.append(
            {
                "commit": commit,
                "committed": _iso(stamp),
                "keyed": keyed,
                "rekeyed": rekeyed,
                "widest": min(keyed, key=lambda name: (-replay.reach(name), name)),
            }
        )
        masks.append(mask)
        seen[mask] += 1
        counts["rekeying_half"] += rekeyed >= half
        counts["rekeyed_builds"] += rekeyed

    not_judged = sum(reasons.values())
    document["window"] = {
        **resolved,
        "until": _iso(head_time),
        "days": max(0, round((head_time - opened) / _DAY_S)),
        "truncated": len(commits) < len(read),
    }
    document["commits"] = {
        "read": len(commits),
        "merges_skipped": merges,
        "not_judged": not_judged,
        "not_judged_reasons": [{"reason": r, "commits": n} for r, n in sorted(reasons.items())],
        "replayed": len(commits) - not_judged,
        "outside_project": counts["outside_project"],
        "keying_nothing": counts["keying_nothing"],
        "keying": len(landings),
        "touching_gone_paths": counts["touching_gone_paths"],
        "half": half,
        "rekeying_half": counts["rekeying_half"],
        "rekeyed_builds": counts["rekeyed_builds"],
    }
    changes = [files for _, files in judged]
    document.update(
        elements=_element_rows(replay, direct, seen, changes),
        landings=landings,
        couplings=couplings(replay, changes, direct),
    )
    document["rebuild_cost"] = rebuild_cost(document, masks, replay.closure, replay.project.variables, run_dir)
    return Churn(document, masks, replay.closure, replay, judged)


_ESCAPES = dict(zip(b'abtnvfr"\\', b'\a\b\t\n\v\f\r"\\'))


def _unquoted(line: str) -> str:
    """A path as git prints it by default: C-quoted when it holds a byte outside ASCII or a control."""
    if len(line) < 2 or not (line.startswith('"') and line.endswith('"')):
        return line

    def byte(match) -> bytes:
        token = match.group(1)
        if len(token) == 3:
            return bytes([int(token, 8)])
        return bytes([_ESCAPES[token[0]]]) if token[0] in _ESCAPES else match.group(0)

    raw = line[1:-1].encode("utf-8", "surrogateescape")
    return re.sub(rb"\\([0-3][0-7]{2}|.)", byte, raw).decode("utf-8", "surrogateescape")


def _listed(project_dir: str, text: str) -> list:
    """Per path on stdin, one per line or NUL-terminated, each way it reads relative to the project."""
    root = os.path.abspath(project_dir)
    prefix = _git(project_dir, "rev-parse", "--show-prefix").rstrip("\n")  # "proj/" below the git root
    paths = []
    terminated = "\0" in text  # `-z` output is never quoted
    for line in text.split("\0") if terminated else text.splitlines():
        if not line:
            continue
        path = os.path.normpath(line if terminated else _unquoted(line))
        if os.path.isabs(path) and path.startswith(root + os.sep):
            path = os.path.relpath(path, root)
        readings = (path,)
        if prefix and path.startswith(prefix):  # it may be from the git root, and then it is the rest
            rest = path[len(prefix) :]
            here = os.path.lexists(os.path.join(root, prefix))  # the project has such a directory too
            readings = (path, rest) if here else (rest,)
        paths.append(readings)
    return paths


def _unmatched(replay: "Replay", listed: list) -> int:
    """Listed paths that are, however read, no file of the project and feed no element."""
    root = replay.project.root

    def found(path: str) -> bool:
        inside = not (os.path.isabs(path) or path.split("/")[0] == "..")
        return inside and bool(os.path.lexists(os.path.join(root, path)) or replay.keyed([path]))

    return sum(not any(map(found, readings)) for readings in listed)


def _compared(project_dir: str, spec: str) -> tuple[list, Optional[str]]:
    """What `git diff` is given for `spec`, and what `REV^!` was compared with when git's own reading is wrong:
    of a merge it names almost nothing, of a first commit it compares the checkout."""
    commit = _commit(project_dir, spec[:-2]) if spec.endswith("^!") else None
    if commit is None:
        return [spec], None
    parents = _git(project_dir, "rev-list", "--parents", "-n", "1", commit, "--").split()[1:]
    if len(parents) == 1:
        return [spec], None
    if parents:
        return [parents[0], commit], "first_parent"
    empty = _git(project_dir, "hash-object", "-t", "tree", os.devnull).strip()
    return [empty, commit], "empty_tree"


def _range_end(spec: str) -> Optional[str]:
    """The revision a RANGE ends at, or None where git compares against the checkout."""
    if spec.endswith("^!"):
        return spec[:-2]
    for dots in ("...", ".."):
        if dots in spec:
            return spec.split(dots, 1)[1] or "HEAD"
    return None


def diff(project_dir: str, spec: str, stdin_text: str = "", targets=(), options: Optional[dict] = None) -> Churn:
    """One change set's re-keyed elements: `spec` is a `git diff` range, or `-` for paths read from stdin."""
    head, replay, document = _head_of(project_dir, list(targets), options or {})
    ends_at, against = None, None
    listed = None
    if spec == "-":
        listed = _listed(project_dir, stdin_text)
        files = [path for readings in listed for path in readings]
    else:
        if not spec or spec.startswith("-"):
            raise ProjectError(f"--diff {spec!r} is not a git range.")
        compared, against = _compared(project_dir, spec)
        try:
            out = _git(
                project_dir,
                "diff",
                "--name-only",
                "-z",
                "--no-renames",
                "--relative",
                "--no-ext-diff",
                "--end-of-options",
                *compared,
                "--",
            )
        except ProjectError as error:
            raise ProjectError(f"--diff {spec!r} is not a range git can read here ({error})") from None
        files = [path for path in out.split("\0") if path]
        end = _range_end(spec)
        commit = _commit(project_dir, end) if end else None
        ends_at = commit if commit and commit != head else None
    reason = why_not_judged(files, replay.project)
    mask = replay.mask if reason else replay.rekeyed(replay.keyed(files))
    document["diff"] = {
        "range": spec,
        "judged": reason is None,
        "not_judged_reason": reason,
        "files": len(files) if listed is None else len(listed),
        "elements": sorted(replay.closure.members(mask)),
        "ends_at": ends_at,
    }
    if against:
        document["diff"]["against"] = against
    if listed is not None:
        document["diff"]["unmatched"] = _unmatched(replay, listed)
    return Churn(document, [mask], replay.closure)


def _graph_lines(document: dict) -> list:
    graph = document["graph"]
    options = ", ".join(
        f"{name}={','.join(map(str, value)) if isinstance(value, list) else value}"
        for name, value in graph["options"].items()
    )
    lines = [
        f"Graph: {GRAPH_CONVENTION} at HEAD {document['head'][:9]}; "
        f"{printable('options ' + options) if options else 'no project options'}."
    ]
    if graph["targets"]:
        lines.append(f"Targets: {printable(', '.join(graph['targets']))} and what they depend on.")
    lines += [
        f"Unreadable {entry['kind']} {printable(entry['name'])}: {printable(entry['reason'])}"
        for entry in document["unreadable"]
    ]
    return lines


def render_diff_notes(document: dict) -> list:
    """What `--diff` says beside its element list, which alone goes to stdout."""
    change, total = document["diff"], document["graph"]["element_count"]
    if change["judged"]:
        lines = [
            f"{len(change['elements']):,} of {plural(total, 'element', shown=f'{total:,}')} re-keyed by "
            f"{plural(change['files'], 'changed file')}. {UPPER_BOUND}"
        ]
    else:
        lines = [f"Not judged ({change['not_judged_reason']} changed): printing all {total:,} elements."]
    if change.get("against"):
        what = {"first_parent": "a merge's first parent", "empty_tree": "nothing: the commit has no parent"}
        lines.append(f"{printable(change['range'])} is compared with {what[change['against']]}.")
    if change.get("unmatched"):
        lines.append(
            f"{change['unmatched']:,} of {plural(change['files'], 'listed path')} match nothing in the project."
        )
    if change["ends_at"]:
        lines.append(
            f"The range ends at {change['ends_at'][:9]}, not at HEAD: the graph is HEAD's checkout all the same."
        )
    return lines + _graph_lines(document)


def render_text(document: dict) -> str:
    window, commits = document["window"], document["commits"]
    total = document["graph"]["element_count"]
    if not commits["read"]:
        head = f"No non-merge commit since {window['since']}: nothing to replay."
    else:
        head = (
            f"{commits['keying']:,} of {commits['replayed']:,} replayed commits since {window['since']} re-keyed "
            f"an element; {commits['rekeying_half']:,} re-keyed at least {commits['half']:,} of "
            f"{plural(total, 'element', shown=f'{total:,}')}."
        )
    reasons = ", ".join(f"{r['reason']} {r['commits']:,}" for r in commits["not_judged_reasons"])
    lines = [
        head,
        f"{commits['rekeyed_builds']:,} element builds re-keyed over {plural(window['days'], 'day')}. {UPPER_BOUND}",
        "",
        f"Window: {window['since']} to HEAD ({window['until']})"
        + ("; truncated, the clone is shallow." if window["truncated"] else "."),
        f"Commits: {commits['read']:,} non-merge read, {commits['merges_skipped']:,} merges skipped; "
        f"{commits['not_judged']:,} not judged" + (f" ({reasons})" if reasons else "") + ".",
        f"Replayed: {commits['outside_project']:,} outside the project, {commits['keying_nothing']:,} keyed "
        f"nothing; {commits['touching_gone_paths']:,} touched a path gone today.",
        *_graph_lines(document),
    ]
    rows = sorted(
        (e for e in document["elements"] if e["direct_commits"]),
        key=lambda e: (-e["direct_commits"] * (e["reach"] + 1), e["name"]),
    )[:_TOP]
    if rows:
        lines += [
            "",
            f"Edited often and reaching far (top {len(rows)}; reach is of {total:,} elements):",
            f"{'commits edited':>14} {'reach':>7} {'commits re-keyed':>16}  element",
        ]
        lines += [
            f"{e['direct_commits']:>14,} {e['reach']:>7,} {e['rekeyed_commits']:>16,}  {printable(e['name'])}"
            + (
                f", {through['commits']:,} of them in {printable(through['path'])}"
                if (through := e["edited_through"])
                else ""
            )
            for e in rows
        ]
        lines += ["", "One commit's set: bga churn --diff COMMIT^!"]
        lines += ["", *render_couplings(document["couplings"])]
    if "causes" in document["rebuild_cost"]:  # with a run the cost is the answer asked for
        lines = [*render_cost(document), "", *lines]
    else:
        lines += ["", *render_classes(document)]
    return "\n".join(lines)
