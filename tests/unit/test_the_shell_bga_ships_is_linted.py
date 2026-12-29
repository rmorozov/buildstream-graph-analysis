"""UX-3747: `make lint` reads the shell that runs in a user's sandbox and CI, found by itself, with a pinned shellcheck."""

import pathlib
import re
import shutil
import subprocess
import sys
import sysconfig

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
WRAPPERS = "tools/jobserver/client/wrappers"


@pytest.fixture
def tree(tmp_path):
    """A repository of the shipped shell alone."""
    for name in ("Makefile", ".shellcheckrc", "examples/ci/bga-pilot.sh", "tools/ci_apt.sh", "tools/dev_run.sh"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / name, tmp_path / name)
    shutil.copytree(REPO / "tools/jobserver/client", tmp_path / "tools/jobserver/client")
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    return tmp_path


def _lint(root):
    done = subprocess.run(["make", "-s", "lint-shell"], cwd=root, capture_output=True, text=True)
    return done.returncode, set(re.findall(r"^In (\S+) line", done.stdout, re.M)), done.stdout + done.stderr


def test_the_tree_is_clean(tree):
    code, named, said = _lint(tree)
    assert (code, named) == (0, set()), said


@pytest.mark.parametrize(
    "name",
    [
        f"{WRAPPERS}/make",
        f"{WRAPPERS}/_common.sh",
        f"{WRAPPERS}/flto/cc",
        "tools/jobserver/client/farm/recc",
        "tools/dev_run.sh",
        "examples/ci/bga-pilot.sh",
    ],
)
def test_an_unquoted_variable_is_a_red(tree, name):
    with open(tree / name, "a", encoding="utf-8") as script:
        script.write('\nplanted="$*"\nls $planted\n')
    code, named, said = _lint(tree)
    assert code != 0 and named == {name} and "SC2086" in said, said


@pytest.mark.parametrize("first", ["#!/bin/sh", "#!/usr/bin/env bash", "#!/bin/dash", "#!/bin/bash -e"])
def test_a_new_script_with_no_suffix_is_read(tree, first):
    (tree / WRAPPERS / "wild").write_text(f"{first}\nls $1\n", encoding="utf-8")
    code, named, said = _lint(tree)
    assert code != 0 and named == {f"{WRAPPERS}/wild"}, said


def test_lint_and_the_push_gate_run_it():
    makefile = (REPO / "Makefile").read_text(encoding="utf-8")
    for target in ("lint", "push-check"):
        needs = re.search(rf"^{target}: (.*)$", makefile, re.M).group(1).split()
        assert "lint-shell" in needs, (target, needs)


def test_the_binary_is_the_locked_one():
    locked = re.search(r"^shellcheck-py==(\d+\.\d+\.\d+)", (REPO / "requirements.lock").read_text(), re.M).group(1)
    binary = pathlib.Path(sysconfig.get_path("scripts")) / "shellcheck"
    said = subprocess.run([binary, "--version"], capture_output=True, text=True, check=True).stdout
    assert f"version: {locked}" in said, said


def test_every_switched_off_check_says_why():
    rc = (REPO / ".shellcheckrc").read_text(encoding="utf-8").splitlines()
    bare = [line for at, line in enumerate(rc) if line.startswith("disable=") and not rc[at - 1].startswith("# ")]
    common = (REPO / WRAPPERS / "_common.sh").read_text(encoding="utf-8")
    bare += [line for line in re.findall(r"# shellcheck disable=.*", common) if not re.search(r"=[\w,]+ # \S", line)]
    assert not bare, bare


@pytest.mark.parametrize("shell", ["sh", "bash"])
def test_a_directory_of_path_is_not_a_pattern(tmp_path, shell):
    """What the check found: `[ab]` on PATH was read as `a`, so another tool ran."""
    for name in ("a", "[ab]"):
        (tmp_path / name).mkdir()
        tool = tmp_path / name / "ninja"
        tool.write_text(f"#!/bin/sh\necho 'from {name}'\n", encoding="utf-8")
        tool.chmod(0o755)
    path = f"{REPO / WRAPPERS}:{tmp_path}/[ab]:/usr/bin:/bin"
    done = subprocess.run(
        [shutil.which(shell), REPO / WRAPPERS / "ninja"],
        env={"PATH": path},
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )
    assert done.stdout == "from [ab]\n", done


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
