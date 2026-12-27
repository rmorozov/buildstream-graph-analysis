"""UX-712, UX-2470: the three size counts, and that a lane only shrinks them or says that it does not.

A scratch repository with a package of its own: the base is a commit, and no ledger is a file.
"""

import os
import pathlib
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
TOOL = REPO / "tools" / "dev_sizes.py"
sys.path.insert(0, str(REPO))

from tools import dev_sizes

SMALL = "def f():\n    return 1\n"

#: Eight distinct-looking statements - pylint's `duplicate-code` needs
#: this many matching lines before it reports anything (measured: four
#: identical assignments plus a return did not trigger it, here).
BODY = (
    "    a = 1\n    b = 2\n    c = 3\n    d = 4\n"
    "    e = 5\n    g = 6\n    h = 7\n    return a + b + c + d + e + g + h\n"
)


GROWN = "def f():\n" + BODY
TASK = "docs/backlog/scenarios/UX-9001-a-row.md"


def _git(root, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    cfg = ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
    subprocess.run(["git", *cfg, *args], cwd=root, check=True, capture_output=True, env=env)


def _commit(root, files):
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "x")


@pytest.fixture
def tree(tmp_path):
    root = tmp_path / "tree"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    _commit(root, {"pkg/m.py": SMALL, "pkg/n.py": SMALL, TASK: "# UX-9001: a row\n"})
    return root


def _check(root, base="HEAD^1"):
    cmd = [sys.executable, str(TOOL), "--check", "--root", str(root), "--paths", "pkg"]
    done = subprocess.run([*cmd, *(["--base", base] if base else [])], capture_output=True, text=True, check=False)
    return done.returncode, done.stdout + done.stderr


def _fake_pylint(tmp_path, monkeypatch, script):
    """A `pylint` on `PATH` ahead of the real one, standing in for a broken install."""
    fake = tmp_path / "bin" / "pylint"
    fake.parent.mkdir()
    fake.write_text(script, encoding="utf-8")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{fake.parent}{os.pathsep}{os.environ['PATH']}")


class TestTheThreeCells:
    def test_the_longest_function_and_the_files_lines_are_measured(self, tree):
        _commit(tree, {"pkg/m.py": GROWN + "\n\n" + SMALL})
        assert dev_sizes.measure(tree, ["pkg"])["pkg/m.py"] == {
            "longest_function": 9,
            "file_lines": 13,
            "duplicate_blocks": 0,
        }

    def test_a_duplicate_block_is_counted_in_both_files_that_have_it(self, tree):
        """pylint names whichever module it analysed last, so the count is read from its message."""
        _commit(tree, {"pkg/m.py": GROWN, "pkg/n.py": GROWN.replace("f()", "g()"), "pkg/z.py": SMALL})
        rows = dev_sizes.measure(tree, ["pkg"])
        assert {name: row["duplicate_blocks"] for name, row in rows.items()} == {
            "pkg/m.py": 1,
            "pkg/n.py": 1,
            "pkg/z.py": 0,
        }


class TestTheRatchet:
    def test_a_file_that_grew_is_red_and_the_line_to_write_is_printed(self, tree):
        _commit(tree, {"pkg/m.py": GROWN})
        code, said = _check(tree)
        assert code == 1
        assert "grew: pkg/m.py longest_function 2 -> 9" in said and "**Raises:** `pkg/m.py`" in said
        assert "pkg/n.py" not in said

    def test_a_file_that_shrank_is_clean_and_its_next_growth_is_red(self, tree):
        _commit(tree, {"pkg/m.py": GROWN})
        _commit(tree, {"pkg/m.py": SMALL})
        assert _check(tree)[0] == 0
        _commit(tree, {"pkg/m.py": GROWN})
        assert _check(tree)[0] == 1

    def test_a_file_that_the_base_does_not_have_is_not_judged(self, tree):
        _commit(tree, {"pkg/o.py": "def g():\n" + BODY})
        assert _check(tree)[0] == 0

    def test_a_growth_not_committed_yet_is_seen(self, tree):
        (tree / "pkg/m.py").write_text(GROWN, encoding="utf-8")
        assert _check(tree, "HEAD")[0] == 1


class TestARaiseIsSaidInTheLanesOwnTaskFile:
    def test_a_file_that_a_new_line_names_may_grow_and_no_other(self, tree):
        _commit(tree, {"pkg/m.py": GROWN, TASK: "# UX-9001: a row\n\n**Raises:** `pkg/m.py`\n"})
        code, said = _check(tree)
        assert code == 0 and "raised: pkg/m.py longest_function 2 -> 9" in said, said
        _commit(tree, {"pkg/n.py": "x = 1\n" + GROWN.replace("f()", "g()")})
        code, said = _check(tree, "HEAD~2")
        assert code == 1 and "grew: pkg/n.py" in said and "grew: pkg/m.py" not in said, said

    def test_a_line_that_the_base_has_raises_nothing_more(self, tree):
        _commit(tree, {TASK: "# UX-9001: a row\n\n**Raises:** `pkg/m.py`\n"})
        _commit(tree, {"pkg/m.py": GROWN})
        assert _check(tree)[0] == 1


class TestTheBase:
    def test_a_lane_is_held_against_where_it_left_main_and_main_against_its_last_merge(self, tree):
        _git(tree, "update-ref", "refs/remotes/origin/main", "HEAD")
        _git(tree, "checkout", "-q", "-b", "lane")
        _commit(tree, {"pkg/m.py": GROWN})
        _commit(tree, {"docs/x.md": "x\n"})
        assert _check(tree, None)[0] == 1
        _git(tree, "checkout", "-q", "main")
        _git(tree, "merge", "-q", "--no-ff", "lane")
        _git(tree, "update-ref", "refs/remotes/origin/main", "HEAD")
        assert _check(tree, None)[0] == 1

    def test_a_lane_with_no_python_measures_nothing(self, tree, tmp_path, monkeypatch):
        _fake_pylint(tmp_path, monkeypatch, "#!/bin/sh\nexit 32\n")
        _commit(tree, {"docs/x.md": "x\n"})
        assert _check(tree)[0] == 0

    def test_a_base_with_none_of_the_paths_is_an_empty_one(self, tree):
        assert dev_sizes.measure_at(tree, "HEAD", ["nowhere"]) == {}


class TestABrokenPylintIsAFailureNotZeroDuplicates:
    """`UX-788`: a swallowed pylint run must not read as a clean sweep."""

    @pytest.mark.parametrize(
        ("script", "said"),
        [("exit 32", "pylint exited 32"), ("echo 'not json'\nexit 0", "pylint did not print JSON")],
    )
    def test_it_is_an_error(self, tree, tmp_path, monkeypatch, script, said):
        _fake_pylint(tmp_path, monkeypatch, f"#!/bin/sh\n{script}\n")
        _commit(tree, {"pkg/m.py": GROWN})
        code, out = _check(tree)
        assert code == 2 and said in out, out


class TestPylintReadsTheFilesInOneOrder:
    """`UX-1126`: R0801's grouping follows file order, so a directory's walk order moved a cell on CI."""

    def test_pylint_is_handed_the_sorted_files_not_the_directory(self, tree, tmp_path, monkeypatch):
        argv = tmp_path / "argv.txt"
        _fake_pylint(tmp_path, monkeypatch, f'#!/bin/sh\nprintf "%s\\n" "$@" > {argv}\necho "[]"\n')
        _commit(tree, {"pkg/z.py": SMALL, "pkg/a.py": SMALL, "pkg/sub/m.py": SMALL})
        dev_sizes.measure(tree, ["pkg"])
        files = [a for a in argv.read_text().splitlines() if not a.startswith("--")]
        assert files == ["pkg/a.py", "pkg/m.py", "pkg/n.py", "pkg/sub/m.py", "pkg/z.py"]
