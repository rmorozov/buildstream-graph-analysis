"""UX-2273: every site that reads a core count is a row in `tools/vcpu/readers.py`, and every row is a site.

The scan covers the git-tracked files of tools/, bga/, examples/ and tests/'s helpers (not tests/unit); comments and
docstrings are stripped, so a site is code or a string a program reads. A planted site in a tracked tree is found for
each pattern; an untracked, ignored or symlinked file is never read.
"""

import ast
import collections
import io
import pathlib
import re
import subprocess
import tokenize

import pytest

from tools.vcpu import readers

REPO = pathlib.Path(__file__).resolve().parents[2]
SELF = "tools/vcpu/readers.py"
CODE = {".py", ".c", ".h", ".cc", ".cpp", ".hpp", ".sh", ".js", ".mjs", ".bst", ".conf", ".yml", ".yaml"}
HASH_COMMENT = {".sh", ".bst", ".conf", ".yml", ".yaml", ""}
FUNCTION = re.compile(r"^(?:[A-Za-z_][\w\s\*]*?\s)?\**([A-Za-z_]\w*)\s*\([^;]*\)\s*\{?\s*$")


def _python_code(text: str) -> list:
    """`text`'s lines with docstrings and comments blanked."""
    lines = text.split("\n")
    try:
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                first = node.body[0] if node.body else None
                if (
                    isinstance(first, ast.Expr)
                    and isinstance(first.value, ast.Constant)
                    and isinstance(first.value.value, str)
                ):
                    for i in range(first.lineno - 1, first.end_lineno):
                        lines[i] = ""
        for token in tokenize.generate_tokens(io.StringIO("\n".join(lines) + "\n").readline):
            if token.type == tokenize.COMMENT:
                row, col = token.start
                lines[row - 1] = lines[row - 1][:col]
    except (SyntaxError, tokenize.TokenError):
        pass
    return lines


def _python_functions(text: str):
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return lambda line: "<module>"
    spans = [
        (n.lineno, n.end_lineno, n.name)
        for n in ast.walk(tree)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]

    def at(line: int) -> str:
        inside = [(start, name) for start, end, name in spans if start <= line <= end]
        return max(inside)[1] if inside else "<module>"

    return at


def _other_code(text: str, suffix: str) -> tuple:
    shell = suffix in HASH_COMMENT
    lines = []
    for line in text.split("\n"):
        bare = line.lstrip()
        if bare.startswith(("#", "//", "/*", "*")):
            lines.append("")
        else:
            lines.append(re.sub(r"\s#\s.*$", "", line) if shell else line)
    heads = [(i, m.group(1)) for i, line in enumerate(text.split("\n"), 1) for m in [FUNCTION.match(line)] if m]

    def at(line: int) -> str:
        before = [name for start, name in heads if start <= line]
        return before[-1] if before else "<file>"

    return lines, at


def tracked(root: pathlib.Path) -> list:
    """The files git tracks under the scan's roots: no walk, so run outputs and caches are never visited."""
    out = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-z", "--", "tools", "bga", "examples", "tests"],
        check=True,
        capture_output=True,
    ).stdout
    names = sorted(n for n in out.decode().split("\0") if n)
    return [root / n for n in names if not n.startswith("tests/") or n.count("/") == 1]


def scan(root: pathlib.Path) -> collections.Counter:
    """`{(file, function, call): reads}` for every PATTERNS hit in `root`'s tracked files, a read counted once each."""
    found: collections.Counter = collections.Counter()
    for path in tracked(root):
        rel = path.relative_to(root).as_posix()
        if path.is_symlink() or not path.is_file() or "__pycache__" in path.parts or rel == SELF:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        if path.suffix not in CODE and not text.startswith("#!"):
            continue
        if path.suffix == ".py":
            lines, at = _python_code(text), _python_functions(text)
        else:
            lines, at = _other_code(text, path.suffix)
        for number, line in enumerate(lines, 1):
            for call, pattern in readers.PATTERNS.items():
                hits = len(re.findall(pattern, line))
                if hits:
                    found[(rel, at(number), call)] += hits
    return found


#: one row per read: a second read of a named call inside a named function is a row of its own
NAMED = collections.Counter((file, function, call) for file, function, call, _, _ in readers.SITES)


def test_the_scan_finds_exactly_the_sites_readers_names():
    found = +scan(REPO)
    assert not found - NAMED, f"unlisted core-count reads (add a row to readers.py): {sorted((found - NAMED).items())}"
    assert not NAMED - found, f"rows naming no read (delete them): {sorted((NAMED - found).items())}"


def _git_tree(path: pathlib.Path) -> pathlib.Path:
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    (path / "tools").mkdir(exist_ok=True)
    return path


def _track(path: pathlib.Path) -> None:
    subprocess.run(["git", "-C", str(path.parent.parent), "add", "-f", "--", str(path)], check=True)


def test_a_second_read_inside_a_named_function_is_an_unlisted_read(tmp_path):
    _git_tree(tmp_path)
    twice = tmp_path / "tools" / "twice.py"
    twice.write_text("import os\n\n\ndef f():\n    a = os.cpu_count()\n    return os.cpu_count()\n")
    _track(twice)
    key = ("tools/twice.py", "f", "cpu_count")
    assert scan(tmp_path)[key] == 2
    assert (scan(tmp_path) - collections.Counter({key: 1}))[key] == 1


def test_every_row_has_a_known_disposition_and_a_reason():
    assert all(d in readers.DISPOSITIONS and why for _, _, _, d, why in readers.SITES)
    assert {d for *_, d, _ in readers.SITES} == set(readers.DISPOSITIONS)


def test_a_dispatch_to_the_meter_is_named_where_the_model_replaces_it():
    by_site = {(f, fn, c): d for f, fn, c, d, _ in readers.SITES}
    assert by_site[("tools/bst_native_build_tracer.py", "read_cpu_sample", "startswith(\"cpu\")")] == "accountant"
    assert by_site[("tools/jobserver/client/wrappers/_common.sh", "bga_run_flto", "nproc")] == "manifest"


@pytest.fixture
def tree(tmp_path):
    return _git_tree(tmp_path)


PLANTS = {
    "cpu[0-9]": 'x = open("/sys/devices/cpu0/online")\n',
    "devices/system/cpu": 'online = open("/sys/devices/system/cpu/online").read()\n',
    "SC_NPROCESSORS": 'n = os.sysconf("SC_NPROCESSORS_ONLN")\n',
    "cpuinfo": 'model = open("/proc/cpuinfo").read()\n',
    "hardware_concurrency": 'n = "std::thread::hardware_concurrency()"\n',
    "getconf": 'n = subprocess.run(["getconf", "_NPROCESSORS_ONLN"])\n',
}


@pytest.mark.parametrize("call", sorted(PLANTS))
def test_a_planted_unlisted_site_is_found(tree, call):
    target = tree / "tools" / "planted_probe.py"
    target.write_text("import os\n\n\ndef probe():\n    " + PLANTS[call])
    _track(target)
    assert ("tools/planted_probe.py", "probe", call) in scan(tree) - NAMED


def test_a_site_in_a_comment_or_a_docstring_is_not_one(tree):
    target = tree / "tools" / "planted_prose.py"
    target.write_text('"""reads /proc/cpuinfo."""\n\n\ndef prose():\n    """nproc"""\n    return 1  # os.cpu_count()\n')
    _track(target)
    assert not +scan(tree)


def test_the_scan_reads_tracked_files_only(tree, monkeypatch):
    read = []
    original = pathlib.Path.read_text
    monkeypatch.setattr(
        pathlib.Path, "read_text", lambda self, *a, **k: read.append(self.name) or original(self, *a, **k)
    )
    body = "import os\n\n\ndef probe():\n    return os.cpu_count()\n"
    (tree / "tools" / "tracked.py").write_text(body)
    _track(tree / "tools" / "tracked.py")
    (tree / "tools" / "untracked.py").write_text(body)
    (tree / ".gitignore").write_text("runs/\n")
    (tree / "tools" / "runs").mkdir()
    (tree / "tools" / "runs" / "ignored.py").write_text(body)
    (tree / "tools" / "loop").symlink_to(tree / "tools")
    (tree / "tools" / "link.py").symlink_to(tree / "tools" / "untracked.py")
    _track(tree / "tools" / "link.py")
    assert set(scan(tree)) == {("tools/tracked.py", "probe", "cpu_count")}
    assert read == ["tracked.py"]
