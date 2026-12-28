"""UX-2193: `blast` and `whatif` exit 2 on a name the run does not hold, so a script cannot read a typo as an answer."""

import json
import shutil
from pathlib import Path

import pytest

from bga import cli

NESTED = Path("tests/fixtures/nested_junctions/run").resolve()
MACRO = Path("tests/fixtures/macro_micro/run").resolve()
SHORT, FULL = "pkgs/e.bst", "junctions/platform.bst:pkgs/e.bst"


def _said(capsys, *argv):
    code = cli.main([str(word) for word in argv])
    return code, capsys.readouterr().out


@pytest.mark.parametrize("fmt", ["text", "json"])
@pytest.mark.parametrize("name", [SHORT, "nosuch.bst"], ids=["a junction's short name", "in no project"])
def test_a_name_the_run_does_not_hold_exits_2_and_still_says_why(capsys, name, fmt):
    code, out = _said(capsys, "blast", name, NESTED, "--format", fmt)
    assert code == 2 and ("No element of that name" in out or "cannot say what" in out), out
    code, out = _said(capsys, "whatif", NESTED, "--element", name, "--format", fmt)
    assert code == 2 and "Not in this run's graph" in out, out


def test_a_name_it_holds_exits_0(capsys):
    assert _said(capsys, "blast", "junctions/platform.bst", NESTED)[0] == 0
    assert _said(capsys, "blast", FULL, NESTED)[0] == 0
    assert _said(capsys, "whatif", NESTED, "--element", FULL)[0] == 0


@pytest.mark.parametrize(
    ("asked", "code"),
    [
        (["--element", "core.bst", "--element", "nosuch.bst"], 2),
        (["--element", "core.bst", "--drop-edge", "lib-a.bst", "core.bst"], 2),
        (["--split", "nosuch.bst"], 2),
        (["--drop-edge", "app.bst", "lib-a.bst"], 2),
        (["--drop-edge", "lib-a.bst", "app.bst"], 0),
        (["--element", "toolchain.bst"], 0),
        ([], 2),
    ],
    ids=[
        "one of two",
        "an edge beside an element",
        "split",
        "no such edge",
        "edge",
        "held but not built",
        "nothing asked",
    ],
)
def test_a_whatif_exits_2_when_any_name_asked_is_unknown(capsys, asked, code):
    assert _said(capsys, "whatif", MACRO, *asked)[0] == code


def test_the_part_it_can_answer_is_still_answered(capsys):
    asked = ["--element", "core.bst", "--drop-edge", "lib-a.bst", "core.bst", "--format", "json"]
    code, out = _said(capsys, "whatif", MACRO, *asked)
    assert code == 2 and json.loads(out)["projected"]["joint_saving_us"] > 0


@pytest.fixture
def project(tmp_path):
    """A project beside a copy of the run, which holds an unread file."""
    shutil.copytree(MACRO, tmp_path / "run")
    (tmp_path / "project.conf").write_text("name: p\nmin-version: 2.0\nelement-path: elements\n")
    (tmp_path / "elements").mkdir()
    (tmp_path / "elements/core.bst").write_text("kind: manual\n")
    (tmp_path / "elements/orphan.bst").write_text("kind: manual\n")
    (tmp_path / "unread.txt").write_text("")
    return tmp_path


@pytest.mark.parametrize(
    ("target", "code"),
    [
        ("elements/orphan.bst", 0),
        ("elements/nosuch.bst", 2),
        ("unread.txt", 0),
        ("project.conf", 0),
        ("https://example.invalid/x.git", 0),
        ("no/such/file.c", 2),
    ],
    ids=[
        "an element file outside the graph",
        "no element file",
        "a file nothing reads",
        "what re-keys everything",
        "a url no source has",
        "a file nowhere",
    ],
)
def test_a_reach_of_zero_is_an_answer_and_a_file_nowhere_is_not(capsys, monkeypatch, project, target, code):
    monkeypatch.chdir(project)
    assert _said(capsys, "blast", target, project / "run", "--project", project)[0] == code
