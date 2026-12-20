"""`dev_close_task.py --check`'s newer properties, kept out of its body.

A module of its own so the size ledger (`UX-712`) holds for the tool it
serves: each function takes the paths it reads rather than importing
the tool, which imports this.
"""

import pathlib
import re
import sys

import dev_breaker_due as breaker

_FILE_ID = re.compile(r"^UX-0*(\d+)-")
_TITLE = re.compile(r"^# (.*)$", re.M)

#: `UX-937`: a §6 line opening with a path - its top-level directory, and
#: its first subdirectory when it has one.
_AREA_PATH = re.compile(r"^([a-z][a-z0-9_]*)/(?:([a-z][a-z0-9_]*)/)?", re.M)

#: `UX-688`: areas are code, not documents - the one top-level directory
#: §6 names that is not an area (`test_every_task_names_its_area.py`).
NOT_AN_AREA = frozenset({"docs"})


def unmerged_paths(ls_files):
    """The paths `git ls-files -u` holds at a merge stage, once each.

    `UX-935`: an unmerged path is listed once per stage, so every count
    read from `git ls-files` mid-merge is inflated by two per conflict.
    """
    return sorted({line.split("\t", 1)[1] for line in ls_files("-u")["all"] if "\t" in line})


def index_is_merged(ls_files, real):
    """`True`, or exit 2 with one line naming a mid-merge index (`UX-935`).

    Only the real index is asked: a `--scenarios` sandbox reads no git.
    """
    unmerged = unmerged_paths(ls_files) if real else []
    if unmerged:
        print(
            f"refused: the git index is unmerged ({len(unmerged)} "
            f"path(s) mid-merge: {', '.join(unmerged)}) - stage the "
            f"resolution with `git add`, then derive; nothing was "
            f"checked or written",
            file=sys.stderr,
        )
        raise SystemExit(2)
    return True


def declared_areas(guide: pathlib.Path, unknown):
    """`UX-937`: every top-level directory §6's tree names, with its first
    subdirectory - read from the tree, not an alternation typed here."""
    try:
        body = guide.read_text(encoding="utf-8")
    except OSError:
        return set()
    section = body.split("## 6.")[-1].split("\n## 7.")[0]
    found = {unknown}
    for top, sub in _AREA_PATH.findall(section):
        if top not in NOT_AN_AREA:
            found |= {top, f"{top}/{sub}"} if sub else {top}
    return found


def _shown(path, repo):
    try:
        return str(path.relative_to(repo))
    except ValueError:
        return str(path)


def id_problems(scenarios: pathlib.Path, repo: pathlib.Path):
    """`UX-920`: an id that names two files, or a heading naming another id.

    Two branches filing under one id merge clean - two new files - and
    `task_file` then answers with the first, so the second is unreachable.
    """
    by_number, headings = {}, {}
    for path in sorted(scenarios.glob("UX-*.md")):
        match = _FILE_ID.match(path.name)
        if match:
            number = int(match.group(1))
            by_number.setdefault(number, []).append(path)
            title = _TITLE.search(path.read_text(encoding="utf-8"))
            said = re.match(r"UX-0*(\d+):", title.group(1)) if title else None
            headings[path] = (number, int(said.group(1)) if said else None)
    problems = [
        f"UX-{number} names {len(paths)} files: " + ", ".join(_shown(p, repo) for p in paths)
        for number, paths in sorted(by_number.items())
        if len(paths) > 1
    ]
    for path, (number, said) in headings.items():
        if said is None:
            problems.append(f"{_shown(path, repo)}: no `# UX-NNN:` heading")
        elif said != number:
            other = ", ".join(_shown(p, repo) for p in by_number.get(said, []))
            problems.append(
                f"{_shown(path, repo)}: heading says UX-{said}, "
                f"filename says UX-{number}" + (f"; UX-{said} is {other}" if other else "")
            )
    return problems


#: `UX-1092`: one `**Guard:**` line above a task's first heading - test
#: files by name, or `none — <reason>`.
_GUARD_LINE = re.compile(r"^\*\*Guard:\*\*[ \t]*(.*)$", re.M)
_GUARD_NAME = re.compile(r"\btest_\w+\.py\b")
_GUARD_NONE = re.compile(r"none\b[\s—–:-]*(.*)$")


def present_guards(tests_root: pathlib.Path):
    """Every `test_*.py` basename under `tests_root`."""
    return {p.name for p in tests_root.rglob("test_*.py")}


def header_guard(text):
    """`(names, reason)` from the `**Guard:**` line - `([], reason)` for
    `none — <reason>` - or `None` when the preamble carries none."""
    found = _GUARD_LINE.search(text.split("\n## ", 1)[0])
    if not found:
        return None
    value = found.group(1).strip()
    none = _GUARD_NONE.match(value)
    if none:
        return [], none.group(1).strip()
    return list(dict.fromkeys(_GUARD_NAME.findall(value))), ""


def guard_problems(scenarios: pathlib.Path, tests_root: pathlib.Path):
    """A task file with no `**Guard:**` line, `none` with no reason, or a
    named file absent under `tests_root`."""
    present, problems = present_guards(tests_root), []
    for path in sorted(scenarios.glob("UX-*.md")):
        if not _FILE_ID.match(path.name):
            continue
        guard = header_guard(path.read_text(encoding="utf-8"))
        if guard is None:
            problems.append(f"{path.name}: no **Guard:** line above its first heading")
            continue
        if guard == ([], ""):
            problems.append(f"{path.name}: **Guard:** names no test_*.py and gives no `none — <reason>`")
        problems += [
            f"{path.name}: **Guard:** {name} is absent from tests/" for name in guard[0] if name not in present
        ]
    return problems


#: `UX-2414`: a breaker Low is a task file only from its second sighting;
#: rows filed below this id keep the file they have.
LOW_FILED_FROM = 2470
_LOW_HEADER = re.compile(r"^\*\*Low:\*\*[ \t]*`([^`]+)` · (\S+)[ \t]*$", re.M)
_PRIORITY_LOW = re.compile(r"\*\*Priority:\*\*\s*Low\b")
_FOUND_BY = re.compile(r"\*\*Found by:\*\*(.*?)(?:\|\s*\*\*|$)", re.M)


def _low_file(path: pathlib.Path, sightings):
    """`(key or None, problem or None)` for one task file filed from `LOW_FILED_FROM` on."""
    head = path.read_text(encoding="utf-8").split("\n## ", 1)[0]
    header, found_by = _LOW_HEADER.search(head), _FOUND_BY.search(head)
    if header:
        key = breaker.low_key(*header.groups())
        seen = len(sightings.get(key, ("", "", []))[2])
        need = breaker.SIGHTINGS_FOR_A_ROW
        return key, (
            None
            if seen >= need
            else f"{path.name}: **Low:** {key} is seen in {seen} round documents, {need} make a row - a first-sighting Low is one line"
        )
    if found_by and "breaker" in found_by.group(1).lower() and _PRIORITY_LOW.search(head):
        return None, f"{path.name}: a breaker Low names no **Low:** `path` · class header to derive its sightings from"
    return None, None


def low_problems(scenarios: pathlib.Path, audits: pathlib.Path):
    """`UX-2414`: a Low seen in two round documents has a task file, and a task file has that second sighting.

    A file is a breaker Low from `LOW_FILED_FROM` on when it is Low priority and its
    `Found by` names the breaker or it carries a `**Low:** `path` · class` header.
    """
    problems = [
        f"{audits.name}/{m}: not `- low · `path` · class · what · `input``" for m in breaker.low_malformed(audits)
    ]
    sightings, headed = breaker.low_sightings(audits), set()
    for path in sorted(scenarios.glob("UX-*.md")):
        number = _FILE_ID.match(path.name)
        if number and int(number.group(1)) >= LOW_FILED_FROM:
            key, problem = _low_file(path, sightings)
            headed.add(key)
            problems += [problem] if problem else []
    return problems + [
        f"{key}: `{path}` · {fault_class} is in {len(docs)} round documents ({', '.join(docs)}) and has no task file with its **Low:** header"
        for key, (path, fault_class, docs) in sorted(sightings.items())
        if len(docs) >= breaker.SIGHTINGS_FOR_A_ROW and key not in headed
    ]
