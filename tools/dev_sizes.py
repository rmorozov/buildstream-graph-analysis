"""UX-712: the size ratchet - counts for what has no finding identity.

    python3 tools/dev_sizes.py --check               # against the merge-base with origin/main
    python3 tools/dev_sizes.py --check --base HEAD^1 # CI, on a merge commit

Three counts per file under `bga`, `tools`, `.claude/hooks` (`tests/**`
is `UX-690`'s own ledger): the longest function's lines (`ast`), the
file's own line count, and pylint's `duplicate-code` (R0801) block
count - the one pip-installable measure with no finding identity of
its own. Counts only, never seconds (`UX-702` is the timing ledger).

`UX-2470`: both sides are measured and no ledger is committed, so two
lanes that grow different files share no line. A count above the base
is red, unless a task file of this diff names the file on a line that
the base does not have:

    **Raises:** `tools/dev_x.py`
"""

import argparse
import ast
import collections
import concurrent.futures
import io
import json
import pathlib
import re
import subprocess
import sys
import tarfile
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[1]
DEFAULT_PATHS = ("bga", "tools", ".claude/hooks")
SCENARIOS = "docs/backlog/scenarios"
CELLS = ("longest_function", "file_lines", "duplicate_blocks")

#: A `duplicate-code` message's own participant lines: `==module:[a:b]`.
DUP_LINE = re.compile(r"^==([\w.]+):\[(\d+):(\d+)\]$")

#: A growth's own line in the lane's task file.
RAISES = re.compile(r"^\+\*\*Raises:\*\*(.*)$", re.M)

#: pylint's exit code is a bitmask; 8 is the `refactor` category R0801
#: sets and nothing else can, since every other check is disabled.
PYLINT_OK_CODES = (0, 8)


class PylintFailure(Exception):
    """pylint's answer cannot be trusted: a bad exit or unreadable output."""


def iter_py_files(root, paths):
    root = pathlib.Path(root)
    for rel in paths:
        base = root / rel
        if base.is_file() and base.suffix == ".py":
            yield base
        elif base.is_dir():
            yield from sorted(base.rglob("*.py"))


def longest_function_lines(text):
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return 0
    longest = 0
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            end = getattr(node, "end_lineno", None)
            if end is not None:
                longest = max(longest, end - node.lineno + 1)
    return longest


def module_index(root, files):
    """Both ways pylint names a file - the full dotted path from
    `root` (`bga.ingest.__init__`, and `bga` for the package's own
    `__init__.py`), and the bare stem it falls back to for a directory
    with no `__init__.py` of its own (`.claude/hooks`, in this repo).
    A bare stem shared by more than one file maps to nothing rather
    than to either."""
    dotted, bare = {}, collections.defaultdict(set)
    for path in files:
        parts = path.relative_to(root).with_suffix("").parts
        rel = path.relative_to(root).as_posix()
        dotted[".".join(parts)] = rel
        stem_parts = parts[:-1] if parts[-1] == "__init__" else parts
        if stem_parts:
            dotted[".".join(stem_parts)] = rel
            bare[stem_parts[-1]].add(rel)
    return dotted, {stem: rel for stem, rels in bare.items() if len(rels) == 1 for rel in rels}


def duplicate_blocks(root, paths, files):
    """Per-file R0801 count. pylint attributes every finding in a run
    to whichever module it happened to be analysing last, not to the
    files the duplication is actually in - a proxy this reads around
    by parsing the `==module:[start:end]` lines out of the message
    body instead, which name the real participants, and resolving
    those against `module_index` rather than the filesystem."""
    root = pathlib.Path(root).resolve()
    dotted, bare = module_index(root, files)
    # pylint's R0801 grouping depends on file order, and a directory walks in the filesystem's order.
    ordered = sorted(path.relative_to(root).as_posix() for path in files)
    cmd = ["pylint", "--disable=all", "--enable=duplicate-code", "--output-format=json", *ordered]
    run = subprocess.run(cmd, cwd=root, capture_output=True, text=True, check=False)
    if run.returncode not in PYLINT_OK_CODES:
        raise PylintFailure(f"pylint exited {run.returncode}: {run.stderr.strip()}")
    try:
        raw = json.loads(run.stdout or "[]")
    except json.JSONDecodeError as exc:
        raise PylintFailure(f"pylint did not print JSON: {exc}") from exc
    counts = collections.Counter()
    for item in raw:
        if item.get("symbol") != "duplicate-code":
            continue
        files_in_group = set()
        for line in item.get("message", "").splitlines():
            match = DUP_LINE.match(line.strip())
            if not match:
                continue
            module = match.group(1)
            rel = dotted.get(module) or bare.get(module.split(".")[-1])
            if rel is not None:
                files_in_group.add(rel)
        for rel in files_in_group:
            counts[rel] += 1
    return counts


def measure(root, paths):
    root = pathlib.Path(root).resolve()
    paths_found = list(iter_py_files(root, paths))
    dup = duplicate_blocks(root, paths, paths_found) if paths_found else {}
    files = {}
    for path in paths_found:
        rel = path.relative_to(root).as_posix()
        text = path.read_text(encoding="utf-8", errors="replace")
        files[rel] = {
            "longest_function": longest_function_lines(text),
            "file_lines": len(text.splitlines()),
            "duplicate_blocks": dup.get(rel, 0),
        }
    return files


def _git(root, *args, text=True):
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=text, check=True).stdout


def default_base(root):
    """What this lane left `origin/main` at; on `main` itself, the commit before its last merge."""
    base = _git(root, "merge-base", "HEAD", "origin/main").strip()
    return "HEAD^1" if base == _git(root, "rev-parse", "HEAD").strip() else base


def measure_at(root, base, paths):
    """`measure` of the tree at `base`, unpacked into a directory of its own."""
    there = _git(root, "ls-tree", "--name-only", base, "--", *paths).split()
    with tempfile.TemporaryDirectory(prefix="bga-sizes-") as scratch:
        packed = _git(root, "archive", "--format=tar", base, "--", *there, text=False) if there else None
        if packed:
            with tarfile.open(fileobj=io.BytesIO(packed)) as tar:
                tar.extractall(scratch, filter="data")
        return measure(scratch, paths)


def declared(root, base):
    """Each file that a `**Raises:**` line of this diff names; one that `base` has already is spent."""
    lines = RAISES.findall(_git(root, "diff", "--unified=0", base, "--", SCENARIOS))
    return {name for line in lines for name in re.findall(r"`([^`]+\.py)`", line)}


def grown_cells(current, before):
    """`(file, cell, old, new)` for every cell of a file in both trees that reads higher now; a new file is not judged."""
    return [
        (rel, cell, before[rel][cell], current[rel][cell])
        for rel in sorted(before.keys() & current.keys())
        for cell in CELLS
        if current[rel][cell] > before[rel][cell]
    ]


def check(root, base, paths):
    root = pathlib.Path(root).resolve()
    base = base or default_base(root)
    if not [name for name in _git(root, "diff", "--name-only", base, "--", *paths).split() if name.endswith(".py")]:
        print(f"sizes ok: no Python file of {', '.join(paths)} differs from {base[:9]}")
        return 0
    with concurrent.futures.ThreadPoolExecutor(2) as both:
        was, now = both.submit(measure_at, root, base, paths), both.submit(measure, root, paths)
        before, current = was.result(), now.result()
    raised, red = declared(root, base), []
    for rel, cell, old, new in grown_cells(current, before):
        print(f"{'raised' if rel in raised else 'grew'}: {rel} {cell} {old} -> {new}")
        red += [] if rel in raised else [rel]
    if red:
        print("shrink it, or say why in this task's file, with a header line:")
        print("**Raises:** " + ", ".join(f"`{rel}`" for rel in dict.fromkeys(red)))
        return 1
    print(f"sizes ok: {len(current)} file(s) measured against {base[:9]}")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--check", action="store_true", required=True)
    parser.add_argument("--base", help="the commit to hold this tree against")
    parser.add_argument("--root", type=pathlib.Path, default=REPO)
    parser.add_argument("--paths", nargs="+", default=list(DEFAULT_PATHS))
    args = parser.parse_args(argv)
    try:
        return check(args.root, args.base, args.paths)
    except PylintFailure as exc:
        print(f"error: {exc}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
