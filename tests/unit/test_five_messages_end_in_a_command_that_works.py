"""`UX-2855`: five messages that stopped a newcomer now end in a command that runs, or leave the wrong question out."""

import json
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import sys

import pytest

from bga.cli import main
from bga.edge_whatif import pruning_edges
from bga.ingest.loader import load_graph
from tools import bga_doctor

REPO = pathlib.Path(__file__).resolve().parents[2]
FIXTURE = REPO / "tests/fixtures/macro_micro"

BST = """#!{python}
import sys
progress = "[00:00:00][        ][    main:core activity                 ] "
sys.stderr.write((progress + "START   Resolving elements\\n") * 400)
sys.stderr.write("project.conf [line 16 column 2]: Failed to load element plugin 'cmake': {why}\\n")
sys.exit(255)
"""
NO_PACKAGE = "No package metadata was found for buildstream-plugins"


def _printed(text):
    """Every `bga …` command a report prints, as argv after `bga`."""
    return [
        shlex.split(line)[1:] for line in re.findall(r"(?:^|: )\s*(bga (?:whatif|correlate|blast) .*)$", text, re.M)
    ]


def _bst_on_path(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "bst").write_text(BST.format(python=sys.executable, why=NO_PACKAGE))
    (bin_dir / "bst").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    project = tmp_path / "project"
    (project / "elements").mkdir(parents=True)
    (project / "project.conf").write_text("name: x\nmin-version: 2.0\nelement-path: elements\n")
    (project / "elements" / "app.bst").write_text("kind: cmake\n")
    return project


def test_an_empty_whatif_prints_two_that_answer(capsys):
    run = str(FIXTURE / "run")
    assert main(["whatif", run]) == 2
    commands = _printed(capsys.readouterr().out)
    assert [("--element" in argv, "--drop-edge" in argv) for argv in commands] == [(True, False), (False, True)]
    for argv in commands:
        assert main(argv) == 0
        assert "Refused" not in capsys.readouterr().out


def test_a_passed_plane_2_report_is_passed_to_the_next_command(tmp_path, capsys):
    shutil.copytree(FIXTURE / "run", tmp_path / "capture" / "run")
    run, report = str(tmp_path / "capture" / "run"), str(tmp_path / "elsewhere.json")
    shutil.copy(FIXTURE / "plane2.json", report)
    assert main(["analyze", run, "--plane2", report]) == 0
    said = capsys.readouterr().out
    joins = [argv for argv in _printed(said) if argv[0] == "correlate"]
    assert joins and "Plane 2 was not captured" not in said
    for argv in joins:
        assert main(argv) == 0, argv
        capsys.readouterr()


def test_the_doctor_names_the_package_to_install(tmp_path, monkeypatch):
    project = _bst_on_path(tmp_path, monkeypatch)
    (check,) = bga_doctor.check_project_loads(str(project))
    assert (check["status"], check["remedy"]) == (bga_doctor.FAIL, "pip install buildstream-plugins")


def test_a_blast_that_cannot_read_the_project_says_why_and_not_the_log(tmp_path, monkeypatch):
    project = _bst_on_path(tmp_path, monkeypatch)
    done = subprocess.run(
        [sys.executable, "-m", "bga.cli", "blast", "app.bst", "--no-cost"],
        cwd=project,
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": str(REPO)},
    )
    assert done.returncode == 2 and NO_PACKAGE in done.stderr
    assert "main:core activity" not in done.stderr, done.stderr[:400]
    assert "bga blast app.bst --no-cost --target app.bst" in done.stderr


@pytest.mark.parametrize("kind,asks", (("stack", False), ("manual", True)))
def test_a_stack_is_not_asked_whether_it_needs_its_member(tmp_path, kind, asks):
    """`all.bst` lists `m.bst` and `n.bst`; `app.bst` is the target above it."""
    kinds = {"m.bst": "manual", "n.bst": "manual", "all.bst": kind, "app.bst": "manual"}
    edges = [("m.bst", "all.bst"), ("n.bst", "all.bst"), ("all.bst", "app.bst")]
    (tmp_path / "graph.json").write_text(
        json.dumps(
            {
                "elements": [
                    {"uid": uid, "cache_key": None, "element_kind": of, "requested_target": uid == "app.bst"}
                    for uid, of in kinds.items()
                ],
                "dependencies": [{"predecessor": p, "successor": s, "dependency_type": "build"} for p, s in edges],
            }
        )
    )
    asked = pruning_edges(load_graph(tmp_path / "graph.json"))
    assert (("m.bst", "all.bst") in asked) is asks, asked
