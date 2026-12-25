"""UX-2907: a `plane2.json` beside the run that holds no object costs Plane 2 alone, in one sentence naming the file."""

import shutil
from pathlib import Path

import pytest

from bga import cli, plane2

MACRO = Path("tests/fixtures/macro_micro").resolve()
BODIES = {"list": b"[]", "string": b'"x"', "null": b"null", "cut": b"{", "not utf-8": b"\xff\xfe{}"}


def _snapshot(where, body):
    shutil.copytree(MACRO, where)
    (where / "plane2.json").write_bytes(body)
    return where / "run"


def _said(capsys, *argv):
    code = cli.main([str(word) for word in argv])
    said = capsys.readouterr()
    return code, said.out, said.err


@pytest.mark.parametrize("command", ["analyze", "floors"])
@pytest.mark.parametrize("body", BODIES.values(), ids=BODIES)
def test_the_run_is_analyzed_without_it(capsys, tmp_path, command, body):
    run = _snapshot(tmp_path / "s", body)
    code, out, err = _said(capsys, command, run)
    (warned,) = [line for line in err.splitlines() if line.startswith("Warning:")]
    assert code == 0 and "plane2.json could not be read (" in warned and "has no attribute" not in err + out


@pytest.mark.parametrize("body", BODIES.values(), ids=BODIES)
def test_compare_reads_both_sides_without_it(capsys, tmp_path, body):
    runs = [_snapshot(tmp_path / name, body) for name in ("a", "b")]
    reports = [run.parent / "plane2.json" for run in runs]
    whole = _said(capsys, "compare", *(_snapshot(tmp_path / name, b"{}") for name in ("c", "d")))[0]
    code, _out, err = _said(capsys, "compare", *runs)
    assert code == whole == 0 and all(f"{path} could not be read (" in err for path in reports), err
    passed = ["--baseline-plane2", reports[0], "--candidate-plane2", reports[1]]
    code, _out, err = _said(capsys, "compare", *runs, *passed)
    assert code == 0 and "continuing without the memory note" in err and "Traceback" not in err, err


def test_the_sentence_says_what_the_file_holds(capsys, tmp_path):
    assert "it holds a JSON list, not a report object" in _said(capsys, "analyze", _snapshot(tmp_path / "s", b"[]"))[2]


@pytest.mark.parametrize("body", BODIES.values(), ids=BODIES)
def test_a_report_nothing_could_be_read_from_is_not_one_that_recorded_nothing(tmp_path, body):
    run = _snapshot(tmp_path / "s", body)
    (tmp_path / "s/plane2.log.gz").write_bytes(b"")
    assert plane2.absence(str(run)) is None


def test_correlate_refuses_one_that_is_not_utf_8(capsys, tmp_path):
    code, _out, err = _said(capsys, "correlate", _snapshot(tmp_path / "s", BODIES["not utf-8"]))
    assert code == 2 and "is not valid JSON" in err
