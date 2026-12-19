"""UX-2199: each `bga capture run` line of jobserver.md's "Trying it on your own project" parses as printed.

The line goes through `bga.cli`'s `--jobserver auto` rewrite, then the tracer's own parser, which hands back the
positionals before `--` and `bst` at the head of the command. A `bst` read as PROJECT_DIR or OUTPUT is refused
naming the positionals, never "needs `bst` itself".
"""

import argparse
import os
import pathlib
import re
import shlex

import pytest

from bga import cli
from tools import bst_native_build_tracer as tracer

REPO = pathlib.Path(__file__).resolve().parents[2]
GUIDE = REPO / "docs" / "guides" / "jobserver.md"


class Parsed(Exception):
    pass


def _section():
    text = GUIDE.read_text()
    start = text.index("### Trying it on your own project")
    return text[start : text.index("\n## ", start)]


def _lines():
    return re.findall(r"`(bga capture run [^`]+)`", _section())


def _parse(argv, monkeypatch):
    """The namespace the tracer's parser returns for `argv` (after `bga.cli`'s rewrite), before anything runs."""
    original = argparse.ArgumentParser.parse_args

    def parse(self, args=None, namespace=None):
        raise Parsed(original(self, args, namespace))

    monkeypatch.setattr(os, "environ", os.environ.copy())
    monkeypatch.setattr(argparse.ArgumentParser, "parse_args", parse)
    with pytest.raises(Parsed) as caught:
        tracer.main(["run", *cli._translate_capture_jobserver(["capture", "run", *argv])[2:]])
    return caught.value.args[0]


def _run(argv, capsys):
    try:
        code = tracer.main(["run", *argv])
    except SystemExit as exit_:
        code = exit_.code
    return code, capsys.readouterr().err


def test_the_guide_prints_two_capture_run_lines():
    lines = _lines()
    assert len(lines) == 2, lines
    assert "--bst-patch jobserver" in lines[1] and "--jobserver off" in lines[0]


@pytest.mark.parametrize("which", [0, 1])
def test_each_printed_line_has_both_positionals_and_bst_at_the_head(which, monkeypatch):
    argv = shlex.split(_lines()[which])[3:]
    args = _parse(argv, monkeypatch)
    cmd = args.cmd[1:] if args.cmd[:1] == ["--"] else args.cmd
    assert (args.project_dir, args.output) == ("PROJECT_DIR", "OUTPUT")
    assert tracer.is_bst_command(cmd) and cmd[1:] == ["--builders", "N", "build", "TARGET"]


def test_the_protocol_row_is_a_link_to_a_heading_that_exists():
    text = GUIDE.read_text()
    [target] = re.findall(r"\]\((\.\./design/jobserver-protocol\.md)#actors\)", text)
    assert re.search(r"^## Actors$", (GUIDE.parent / target).resolve().read_text(), re.M)


@pytest.mark.parametrize(
    "argv,named",
    [
        (["--bst-patch", "jobserver", "--", "/venv/bin/bst", "build", "t.bst"], "PROJECT_DIR and OUTPUT"),
        (["--bst-patch", "jobserver", "--", "bst", "--builders", "4", "build", "t.bst"], "PROJECT_DIR and OUTPUT"),
        (["--bst-patch", "jobserver", "P", "--", "bst", "build", "t.bst"], "OUTPUT is missing"),
        (["P", "--", "bst", "build", "t.bst"], "OUTPUT is missing"),
    ],
)
def test_a_bst_read_as_a_positional_names_the_missing_ones(argv, named, capsys):
    code, err = _run(["--jobserver", "4", *argv], capsys)
    assert code == 2
    assert named in err and "PROJECT_DIR OUTPUT -- bst" in err
    assert "needs `bst` itself" not in err


def test_a_real_output_ending_in_bst_is_not_refused(capsys):
    """No `--jobserver`, so `--bst-patch` stops at its own first refusal: past the positionals check."""
    code, err = _run(["--bst-patch", "jobserver", "P", "runs/bst", "--", "/venv/bin/bst", "build", "t.bst"], capsys)
    assert code == 2 and "missing" not in err and "which is off" in err


def test_a_directory_named_bst_in_the_cwd_is_the_accepted_miss(tmp_path, monkeypatch, capsys):
    """`-- bst build t.bst` beside a `bst/` directory reads PROJECT_DIR `bst`, OUTPUT `build`: left to the old refusal."""
    (tmp_path / "bst").mkdir()
    monkeypatch.chdir(tmp_path)
    code, err = _run(["--jobserver", "4", "--bst-patch", "jobserver", "--", "bst", "build", "t.bst"], capsys)
    assert code == 2 and "needs `bst` itself" in err


def test_an_output_that_is_an_existing_directory_named_bst_is_not_refused_as_a_missing_one(
    tmp_path, monkeypatch, capsys
):
    """`run P bst -- make`: OUTPUT `bst` is a directory here, so the positionals are all there and the old refusal speaks."""
    (tmp_path / "bst").mkdir()
    monkeypatch.chdir(tmp_path)
    code, err = _run(["--jobserver", "4", "--bst-patch", "jobserver", "P", "bst", "--", "make"], capsys)
    assert code == 2 and "missing" not in err and "needs `bst` itself" in err
