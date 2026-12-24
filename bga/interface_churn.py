"""`UX-1804`: `interface-churn/v1`, how often a source repository's interface files change.

Reads commits and trees and no file content, so a `--filter=blob:none` clone answers without a download. A release
is a tag in the range, compared with the nearest one before it. A file that changed at every release is marked a
version stamp: its bytes move with the version, whatever its declarations do.
"""

import os
from collections import Counter
from typing import Optional

from . import schemas
from .churn import _commit, _git, _NoGit, _shallow_boundary, log_rows
from .plural import plural
from .project_graph import ProjectError, printable

UPPER_BOUND = "An upper bound per file: a comment-only edit counts."
_TOP = 10


def _repository(path: str) -> str:
    """The directory git is asked in: the top of a checkout, or a bare clone."""
    try:
        if _git(path, "rev-parse", "--is-bare-repository").strip() == "true":
            return path
        return _git(path, "rev-parse", "--show-toplevel").rstrip("\n")
    except _NoGit:
        raise
    except ProjectError as error:
        raise ProjectError(f"{path} is not a git repository ({error}).") from None


def _range(repository: str, spec: str) -> dict:
    start, dots, end = spec.partition("..")
    if not (dots and start) or end.startswith("."):
        raise ProjectError(f"{spec!r} is not a range START..END; END is HEAD when left out.")
    end = end or "HEAD"
    found = {"start": start, "end": end}
    for side in ("start", "end"):
        commit = _commit(repository, found[side])
        if commit is None:
            raise ProjectError(f"{found[side]!r} is no commit in {repository}.")
        found[f"{side}_commit"] = commit
    return found


def _pathspecs(globs: list) -> list:
    """`*` stays in its directory and `**` crosses them; a plain name is a file or a whole directory."""
    return [f":(top,glob){glob}" for glob in globs]


def _paths(out: str) -> list:
    return [path for path in out.split("\0") if path]


def _files_at(repository: str, commit: str, glob: str) -> list:
    empty = _git(repository, "hash-object", "-t", "tree", os.devnull).strip()
    return _changed(repository, empty, commit, [glob])


def _changed(repository: str, before: str, after: str, globs: list) -> list:
    """The interface files two trees differ in: plumbing, so no user setting renames or hides one."""
    return _paths(
        _git(
            repository, "diff-tree", "-r", "-z", "--name-only", "--no-renames", before, after, "--", *_pathspecs(globs)
        )
    )


def _touching(repository: str, revisions: list, globs: list) -> dict:
    """`{commit: its interface files}` for the non-merge commits that changed one."""
    out = _git(
        repository,
        "log",
        "--full-history",  # else a branch merged without its changes drops out of the count
        "--no-merges",
        "--no-renames",
        "--no-ext-diff",
        "--name-only",
        "-z",
        "--format=%x00%H",
        *revisions,
        "--",
        *_pathspecs(globs),
    )
    return {commit: files for (commit,), files in log_rows(out, 1)}


def _tags(repository: str, order: dict, pattern: Optional[str]) -> dict:
    """`{commit: its tags}` over the range, oldest first; `order` places each commit of it."""
    where = f"refs/tags/{pattern}" if pattern else "refs/tags"
    out = _git(
        repository, "for-each-ref", "--format=%(objectname) %(*objectname) %(*objecttype) %(refname:strip=2)", where
    )
    tagged: dict[str, list] = {}
    for line in out.splitlines():
        direct, peeled, kind, name = line.split(" ", 3)
        commit = _commit(repository, f"refs/tags/{name}") if kind == "tag" else peeled or direct  # git before 2.45
        if commit and commit in order:
            tagged.setdefault(commit, []).append(name)
    return {commit: sorted(tagged[commit]) for commit in sorted(tagged, key=order.__getitem__)}


def _releases_before(asked: dict, walked: list, tagged: dict) -> dict:
    """`{tagged commit: the tagged commits before it with none between}`; START is one."""
    marks = {asked["start_commit"]: 1}
    marks.update((commit, 2 << at) for at, commit in enumerate(tagged))
    behind: dict[str, int] = {}  # the releases each commit descends from, as bits
    for commit, *parents in walked:
        mask = 0
        for parent in parents:
            mask |= behind.get(parent, 0) | marks.get(parent, 0)
        behind[commit] = mask
    found = {}
    for commit in tagged:
        reached = {other: bit for other, bit in marks.items() if behind[commit] & bit}
        further = 0
        for other in reached:
            further |= behind.get(other, 0)
        found[commit] = [other for other, bit in reached.items() if not further & bit]
    return found


def _releases(repository: str, asked: dict, walked: list, tagged: dict, globs: list) -> tuple[list, list]:
    """One row per tagged commit against the nearest release before it, and the tags with none before them."""
    rows, alone = [], []
    names = {commit: tags[0] for commit, tags in tagged.items()} | {asked["start_commit"]: asked["start"]}
    for commit, before in _releases_before(asked, walked, tagged).items():
        if not before:
            alone += tagged[commit]
            continue
        if len(before) > 1:  # lines joined: the one fewest commits away, as `git describe` takes it
            away = {o: int(_git(repository, "rev-list", "--count", commit, f"^{o}", "--")) for o in before}
            before = sorted(before, key=lambda o: (away[o], names[o]))
        files = _changed(repository, before[0], commit, globs)
        rows.append({"tags": tagged[commit], "commit": commit, "since": names[before[0]], "files": files})
    return rows, alone


def read(repository: str, spec: str, globs: list, tags: Optional[str] = None) -> dict:
    """The document: `globs` over the range `spec` of the git repository at `repository`."""
    if any(not glob for glob in globs):
        raise ProjectError("a glob is empty.")
    git_dir = _repository(repository)
    asked = _range(git_dir, spec)
    revisions = [f"^{asked['start_commit']}", asked["end_commit"]]
    boundary = _shallow_boundary(git_dir)
    commits = [c for c in _git(git_dir, "rev-list", "--no-merges", *revisions, "--").split() if c not in boundary]
    touching = {c: files for c, files in _touching(git_dir, revisions, globs).items() if c not in boundary}
    out = _git(git_dir, "rev-list", "--topo-order", "--reverse", "--parents", *revisions, "--")
    walked = [line.split() for line in out.splitlines()]
    order = {commit: at for at, (commit, *_) in enumerate(walked)}
    tagged = _tags(git_dir, order, tags)
    rows, alone = _releases(git_dir, asked, walked, tagged, globs)

    matched = {glob: _files_at(git_dir, asked["end_commit"], glob) for glob in globs}
    present = {path for paths in matched.values() for path in paths}
    by_commit = Counter(path for files in touching.values() for path in files)
    by_release = Counter(path for row in rows for path in row["files"])
    stamps = {path for path, count in by_release.items() if count == len(rows)}

    def besides(changes) -> int:
        return sum(1 for files in changes if set(files) - stamps)

    return schemas.stamp(
        {
            "range": asked,
            "globs": [{"glob": glob, "files": len(matched[glob])} for glob in globs],
            "upper_bound": UPPER_BOUND,
            "truncated": bool(boundary & order.keys()),
            "commits": {
                "read": len(commits),
                "touching": len(touching),
                "touching_besides_stamps": besides(touching.values()),
            },
            "releases": {
                "tags": tags,
                "compared": len(rows),
                "touching": sum(1 for row in rows if row["files"]),
                "touching_besides_stamps": besides(row["files"] for row in rows),
                "without_a_release_before": alone,
                "rows": [
                    {
                        "tags": row["tags"],
                        "commit": row["commit"],
                        "since": row["since"],
                        "files": len(row["files"]),
                        "files_besides_stamps": len(set(row["files"]) - stamps),
                    }
                    for row in rows
                ],
            },
            "files": [
                {
                    "path": path,
                    "commits": by_commit[path],
                    "releases": by_release[path],
                    "release_share": by_release[path] / len(rows) if rows else None,
                    "stamp": path in stamps,
                    "present": path in present,
                }
                for path in sorted(set(by_commit) | set(by_release), key=lambda p: (-by_release[p], -by_commit[p], p))
            ],
        },
        schemas.INTERFACE_CHURN,
    )


def _share(part: int, whole: int) -> str:
    return f"{100 * part / whole:.1f}%" if whole else "-"


def _rate_line(document: dict) -> list:
    """The figure `bga whatif --split` and `bga moves` take, under each way an element can follow the repository."""
    commits, releases = document["commits"], document["releases"]
    if not commits["read"]:
        return []

    def said(block: dict, whole: int) -> str:
        with_stamps, without = block["touching"] / whole, block["touching_besides_stamps"] / whole
        return f"{with_stamps:.3g}" + (f" ({without:.3g} without the stamps)" if without != with_stamps else "")

    rates = [f"{said(commits, commits['read'])} for an element that follows its commits"]
    if releases["compared"]:
        rates.append(f"{said(releases, releases['compared'])} for one pinned to its releases")
    return ["", f"--interface-rate of `bga whatif --split` and `bga moves`: {', '.join(rates)}."]


def render(document: dict) -> str:
    asked, commits, releases = document["range"], document["commits"], document["releases"]
    compared = releases["compared"]
    stamps = [row for row in document["files"] if row["stamp"]]
    lines = [
        f"{commits['touching']:,} of {plural(commits['read'], 'commit', shown=format(commits['read'], ','))} in "
        f"{printable(asked['start'])}..{printable(asked['end'])} changed an interface file "
        f"({_share(commits['touching'], commits['read'])}), and {releases['touching']:,} of "
        f"{plural(compared, 'release')} did ({_share(releases['touching'], compared)})."
    ]
    if stamps:
        lines.append(
            f"Without the version stamps: {commits['touching_besides_stamps']:,} commits "
            f"({_share(commits['touching_besides_stamps'], commits['read'])}) and "
            f"{releases['touching_besides_stamps']:,} releases "
            f"({_share(releases['touching_besides_stamps'], compared)})."
        )
    lines += [UPPER_BOUND, "", *_stamp_lines(document, stamps), *_unread_lines(document)]
    return "\n".join([*lines, *_table(document), *_rate_line(document)])


def _stamp_lines(document: dict, stamps: list) -> list:
    releases = document["releases"]
    lines, compared = [], releases["compared"]
    named = f" matching {printable(releases['tags'])}" if releases["tags"] else ""
    if not compared:
        lines.append(
            f"No tag{named} in the range has a release before it, so no file can be told from a version stamp."
        )
    elif compared == 1:
        lines.append("One release was compared, so any file it changed reads as a stamp: start the range earlier.")
    for row in stamps[:_TOP]:
        lines.append(
            f"Version stamp: {printable(row['path'])} changed at every release ({compared:,} of {compared:,})."
        )
    if len(stamps) > _TOP:
        lines.append(f"and {len(stamps) - _TOP:,} more stamps (all in -f json).")
    return lines


def _unread_lines(document: dict) -> list:
    releases, asked, lines = document["releases"], document["range"], []
    if releases["without_a_release_before"]:
        count = len(releases["without_a_release_before"])
        lines.append(f"Not compared: {plural(count, 'tag')} with no release before it in the range.")
    for glob in document["globs"]:
        if not glob["files"]:
            lines.append(
                f"{printable(glob['glob'])} matches no file at {printable(asked['end'])}: the range removed it, the glob "
                "is off, or the build generates it, which no tree shows."
            )
    if document["truncated"]:
        lines.append("Truncated: the clone is shallow, so the range's older commits are missing.")
    return lines


def _table(document: dict) -> list:
    rows, compared = [row for row in document["files"] if not row["stamp"]], document["releases"]["compared"]
    if not rows:
        return []
    return [
        "",
        f"Changed most (top {min(_TOP, len(rows))} of {len(rows):,} files beside the stamps):",
        f"{'releases':>8} {'share':>6} {'commits':>7}  file",
        *(
            f"{row['releases']:>8,} {_share(row['releases'], compared):>6} {row['commits']:>7,}  "
            f"{printable(row['path'])}{'' if row['present'] else ' (gone at the end)'}"
            for row in rows[:_TOP]
        ),
    ]
