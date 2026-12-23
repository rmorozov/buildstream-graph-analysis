"""UX-2900..2905: every step a `Next:` block prints parses with the real parser and runs.

Steps are read from the printed text, on the committed fixtures and on a temporary store of two snapshots.
`bga snapshot` steps are parsed and not run: they need `bst` and a sandbox.
"""

import pathlib
import shlex
import shutil

import pytest

from bga import cli, next_steps
from tools import bga_snapshot

REPO = pathlib.Path(__file__).resolve().parents[2]
TIMELINE = REPO / "tests/fixtures/with_timeline/run"
MACRO = REPO / "tests/fixtures/macro_micro/run"
PLANE2 = REPO / "tests/fixtures/macro_micro/plane2.json"
OLDER, NEWER = "20260101T000000Z", "20260102T000000Z"


def _store(tmp_path, source=MACRO, plane2=PLANE2):
    """A project whose store holds two snapshots of `source`; the newest run's directory."""
    project = tmp_path / "project"
    for stamp in (OLDER, NEWER):
        snapshot = project / ".bga" / "runs" / stamp
        shutil.copytree(source, snapshot / "run")
        if plane2:
            shutil.copy(plane2, snapshot / "plane2.json")
    (project / "project.conf").write_text("name: next\nmin-version: 2.0\n", encoding="utf-8")
    return project / ".bga" / "runs" / NEWER / "run"


def _say(capsys, argv):
    code = cli.main(argv)
    said = capsys.readouterr()
    return code, said.out, said.out + said.err


def _steps(text):
    """`(reason, argv)` per step of the printed `Next:` block; a heading with no step under it fails."""
    lines = text.splitlines()
    if "Next:" not in lines:
        return []
    found, rest = [], lines[lines.index("Next:") + 1 :]
    while len(rest) > 1 and rest[0].startswith("  ") and rest[1].startswith("    bga "):
        found.append((rest[0].strip(), shlex.split(rest[1])))
        rest = rest[2:]
    assert found, f"`Next:` with no step under it:\n{text[-600:]}"
    return found


def _runs(capsys, argv):
    """`argv` parses into the command it names, and that command answers."""
    assert argv[0] == "bga", argv
    if argv[1] == "snapshot":
        parsed = bga_snapshot.create_parser().parse_args(argv[2:])
        assert [token for token in parsed.cmd if token != "--"][0] == "bst", argv
        return
    try:
        cli.create_parser().parse_args(argv[1:])
    except SystemExit:
        pytest.fail(f"the parser rejects `{shlex.join(argv)}`")
    code, _out, said = _say(capsys, argv[1:])
    assert code == 0, (argv, said[-800:])
    assert "Refused" not in said and "Refusing" not in said, (argv, said[-800:])


def _printed_and_run(capsys, argv):
    """What `bga ARGV` prints as next steps, each of them run."""
    code, out, said = _say(capsys, argv)
    assert code == 0, said[-800:]
    steps = _steps(out)
    for _reason, step_argv in steps:
        _runs(capsys, step_argv)
    return [step_argv for _reason, step_argv in steps]


class TestTheBlock:
    def test_no_steps_print_no_heading(self):
        assert next_steps.render([]) == []
        assert next_steps.appended("answer", []) == "answer"

    def test_a_step_is_its_reason_and_its_command(self):
        one = next_steps.step("i", "why", ["bga", "blast", "a b.bst", "@last"], "s")
        assert next_steps.appended("answer", [one]) == "answer\n\nNext:\n  why\n    bga blast 'a b.bst' @last"


class TestAnalyzeAlreadyPrintsOne:
    @pytest.mark.parametrize("run", [TIMELINE, MACRO], ids=["with_timeline", "macro_micro"])
    def test_outside_a_store(self, capsys, run):
        assert _printed_and_run(capsys, ["analyze", str(run)])

    def test_in_a_store(self, tmp_path, monkeypatch, capsys):
        run = _store(tmp_path)
        monkeypatch.chdir(run.parents[3])
        commands = _printed_and_run(capsys, ["analyze", str(run)])
        assert any(argv[1] == "snapshot" for argv in commands), commands
