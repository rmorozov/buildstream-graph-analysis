"""UX-3451: `bga blast --no-cost` with no snapshot and no `bst` answers from the `.bst` files, as an upper bound."""

import json
import os
import subprocess
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

FILES = {
    "project.conf": "name: p\nmin-version: 2.0\nelement-path: elements\n",
    "elements/core.bst": "kind: manual\nsources:\n- kind: local\n  path: files/core\n",
    "elements/alias.bst": "kind: link\nconfig:\n  target: core.bst\n",
    "elements/app.bst": "kind: manual\nbuild-depends:\n- alias.bst\n",
    "elements/tool.bst": "kind: manual\n(@): inc/flags.yml\n",
    "elements/sub.bst": "kind: junction\nsources:\n- kind: local\n  path: sub\n",
    "elements/uses.bst": "kind: stack\ndepends:\n- sub.bst:a.bst\n",
    "inc/flags.yml": "variables:\n  x: y\n",
    "files/core/main.c": "",
    "sub/project.conf": "name: s\nmin-version: 2.0\n",
    "sub/a.bst": "kind: stack\ndepends:\n- b.bst\n",
    "sub/b.bst": "kind: stack\n",
}


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "p"
    for name, text in FILES.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    return root


def _blast(root, *args, fmt="json"):
    env = {**os.environ, "PYTHONPATH": REPO, "PATH": "/nonexistent"}
    argv = [sys.executable, "-m", "bga.cli", "blast", *args, "--no-cost", "--format", fmt]
    done = subprocess.run(argv, cwd=root, env=env, capture_output=True, text=True)
    return done if fmt == "text" or done.returncode else json.loads(done.stdout)


@pytest.mark.parametrize(
    "target, rebuilt, resolved",
    [
        ("core.bst", ["app.bst", "core.bst"], "element"),  # through a link
        ("alias.bst", ["app.bst"], "element"),
        ("files/core/main.c", ["app.bst", "core.bst"], "path"),
        ("inc/flags.yml", ["tool.bst"], "include"),
        ("tool.bst", ["tool.bst"], "element"),
        ("sub.bst", ["uses.bst"], "junction"),
        ("sub.bst:b.bst", ["uses.bst"], "junction"),  # `uses` names only a.bst, which needs b.bst
        ("sub/b.bst", ["uses.bst"], "junction"),
    ],
)
def test_each_shape_of_target_is_answered_from_the_files(project, target, rebuilt, resolved):
    answer = _blast(project, target)
    assert answer["read_from"] == "files" and answer["measured"] is False
    assert (answer["blast_elements"], answer["resolved_as"]) == (rebuilt, resolved), answer
    assert answer["blast_count"] == len(rebuilt) == answer["building_count"] + answer["assembling_count"]
    assert answer["element_count"] == 4, "a junction and a link are never built, so they are not counted"


def test_the_text_says_what_was_read_and_that_it_is_a_bound(project):
    said = _blast(project, "core.bst", fmt="text").stdout
    assert "Read from the project's .bst files, not a run" in said and "no `bst` on PATH" in said
    assert "An upper bound" in said and "behind a junction is neither read nor counted" in said
    assert "Cost: not measured" in said


def test_a_project_without_a_junction_is_not_told_about_one(project):
    for name in ("elements/sub.bst", "elements/uses.bst"):
        (project / name).unlink()
    assert "junction" not in _blast(project, "core.bst", fmt="text").stdout


def test_what_could_not_be_read_is_named(project):
    (project / "elements" / "app.bst").write_text("kind: manual\nbuild-depends:\n- gone.bst\n")
    assert "gone.bst" in _blast(project, "core.bst")["read_under"]


def test_the_options_it_was_read_under_are_named(project):
    conf = project / "project.conf"
    conf.write_text(conf.read_text() + "options:\n  dbg:\n    type: bool\n    description: d\n    default: False\n")
    (project / "elements" / "tool.bst").write_text("kind: manual\n(?):\n- dbg:\n    depends:\n    - core.bst\n")
    answer = _blast(project, "core.bst")
    assert "dbg=False" in answer["read_under"] and "tool.bst" not in answer["blast_elements"]


def test_a_target_limits_the_graph_and_a_wrong_one_is_refused(project):
    answer = _blast(project, "core.bst", "--target", "app.bst")
    assert answer["project_targets"] == ["app.bst"] and answer["element_count"] == 2
    refused = _blast(project, "core.bst", "--target", "nope.bst")
    assert refused.returncode == 2 and "nope.bst" in refused.stderr and "Traceback" not in refused.stderr


def test_a_name_that_is_nowhere_is_a_miss_not_a_zero(project):
    answer = _blast(project, "nope.bst")
    assert answer["blast_count"] == 0 and answer["miss"]
