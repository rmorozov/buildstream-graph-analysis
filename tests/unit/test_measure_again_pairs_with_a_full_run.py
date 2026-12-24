"""UX-3223: the printed measure-again step of a full run makes a run `compare` pairs with it.

The stand-in capture is incremental on a cache that already holds a build and full on an empty one.
"""

import json
import os
import pathlib
import shlex
import shutil
import tempfile

import pytest

from bga import cli, next_steps
from tools import bga_snapshot, bst_native_build_tracer

REPO = pathlib.Path(__file__).resolve().parents[2]
MACRO = REPO / "tests/fixtures/macro_micro/run"
PLANE2 = REPO / "tests/fixtures/macro_micro/plane2.json"
BASELINE = "20260101T000000Z"


def _mode(run, mode):
    """`run` recorded as `full`, `incremental` or `unknown`."""
    path = run / "run-context.json"
    context = json.loads(path.read_text(encoding="utf-8"))
    if mode == "unknown":
        context.pop("queue_summary")
    elif mode == "incremental":
        context["queue_summary"]["build"] = {"processed": 2, "skipped": 9, "failed": 0}
    path.write_text(json.dumps(context), encoding="utf-8")


def _project(tmp_path, monkeypatch, mode="full", context=None):
    project = tmp_path / "project"
    snapshot = project / ".bga" / "runs" / BASELINE
    shutil.copytree(MACRO, snapshot / "run")
    shutil.copy(PLANE2, snapshot / "plane2.json")
    _mode(snapshot / "run", mode)
    if context:
        (snapshot / "capture-context.txt").write_text(context, encoding="utf-8")
    (project / "project.conf").write_text("name: next\nmin-version: 2.0\n", encoding="utf-8")
    monkeypatch.chdir(project)
    return project


@pytest.fixture
def capture(tmp_path, monkeypatch):
    """A warm cache of the user's own, and a stand-in tracer; returns what each capture saw."""
    warm = tmp_path / "warm"
    warm.mkdir()
    (warm / "built").touch()
    monkeypatch.setenv("XDG_CACHE_HOME", str(warm))
    (tmp_path / "tmp").mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "tmp"))
    monkeypatch.setattr(bga_snapshot, "why_the_build_cannot_start", lambda command: None)
    seen = {"warm": str(warm), "caches": [], "fail": None}

    def stand_in(argv):
        cache = pathlib.Path(os.environ["XDG_CACHE_HOME"])
        seen["caches"].append((str(cache), sorted(os.listdir(cache))))
        if seen["fail"] == "before the build":
            raise RuntimeError("the hook did not compile")
        run = pathlib.Path(argv[argv.index("--run-dir") + 1])
        shutil.copytree(MACRO, run)
        _mode(run, "incremental" if (cache / "built").exists() else "full")
        shutil.copy(PLANE2, argv[argv.index("--") - 1])
        (cache / "built").touch()
        if seen["fail"] == "during the build":
            raise KeyboardInterrupt
        return 0

    monkeypatch.setattr(bst_native_build_tracer, "main", stand_in)
    return seen


def _said(capsys, argv):
    code = cli.main(argv)
    said = capsys.readouterr()
    return code, said.out, said.err


def _snapshot_steps(capsys, argv):
    """Every `bga snapshot` command in the `Next:` block `bga ARGV` prints."""
    out = _said(capsys, argv)[1]
    return [shlex.split(line) for line in out.splitlines() if line.startswith("    bga snapshot ")]


class TestTheCaptureStartsEmpty:
    def test_the_build_sees_an_empty_cache_that_is_put_back(self, tmp_path, monkeypatch, capsys, capture):
        project = _project(tmp_path, monkeypatch)
        assert bga_snapshot.main(["--fresh-cache", "--", "bst", "build", "all.bst"]) == 0
        ((cache, held),) = capture["caches"]
        assert held == [] and cache != capture["warm"] and os.path.isdir(cache)
        assert os.environ["XDG_CACHE_HOME"] == capture["warm"]
        assert f"Fresh cache: {cache}. It is kept; delete it when you are done." in capsys.readouterr().err
        assert "fresh" not in (project / ".bga" / "config").read_text(encoding="utf-8")
        assert bga_snapshot.main(["--no-compare", "--", "bst", "build", "all.bst"]) == 0
        assert capture["caches"][1][0] == capture["warm"], "not remembered"

    def test_an_unset_variable_is_unset_again(self, tmp_path, monkeypatch, capture):
        _project(tmp_path, monkeypatch)
        monkeypatch.delenv("XDG_CACHE_HOME")
        bga_snapshot.main(["--fresh-cache", "--no-compare", "--", "bst", "build", "all.bst"])
        assert "XDG_CACHE_HOME" not in os.environ

    def test_an_interrupted_build_keeps_the_cache_and_names_it(self, tmp_path, monkeypatch, capsys, capture):
        _project(tmp_path, monkeypatch)
        capture["fail"] = "during the build"
        with pytest.raises(KeyboardInterrupt):
            bga_snapshot.main(["--fresh-cache", "--", "bst", "build", "all.bst"])
        cache = capture["caches"][0][0]
        assert os.environ["XDG_CACHE_HOME"] == capture["warm"]
        assert os.path.isdir(cache) and f"Fresh cache: {cache}." in capsys.readouterr().err

    def test_a_capture_that_kept_nothing_leaves_no_directory(self, tmp_path, monkeypatch, capsys, capture):
        _project(tmp_path, monkeypatch)
        capture["fail"] = "before the build"
        with pytest.raises(RuntimeError):
            bga_snapshot.main(["--fresh-cache", "--", "bst", "build", "all.bst"])
        assert os.listdir(tmp_path / "tmp") == [] and "Fresh cache:" not in capsys.readouterr().err
        assert os.environ["XDG_CACHE_HOME"] == capture["warm"]

    def test_a_refused_command_makes_no_directory(self, tmp_path, monkeypatch, capture):
        _project(tmp_path, monkeypatch)
        monkeypatch.setattr(bga_snapshot, "why_the_build_cannot_start", lambda command: "Error: no bst")
        assert bga_snapshot.main(["--fresh-cache", "--", "bst", "build", "all.bst"]) == 2
        assert os.listdir(tmp_path / "tmp") == []


class TestThePrintedStepPairs:
    @pytest.mark.parametrize("command", [["analyze", "@last"], ["whatif", "@last", "--element", "core.bst"]])
    def test_the_step_of_a_full_run_is_compared_without_a_refusal(
        self, tmp_path, monkeypatch, capsys, capture, command
    ):
        _project(tmp_path, monkeypatch)
        (argv,) = _snapshot_steps(capsys, command)
        assert argv == ["bga", "snapshot", "--fresh-cache", "--", "bst", "build", "all.bst"]
        assert bga_snapshot.main(argv[2:]) == 0
        capsys.readouterr()
        code, _out, err = _said(capsys, ["compare", "@" + BASELINE, "@last"])
        assert code == 0 and "Refusing" not in err, err
        # and what the new run is told to do is the same step
        assert _snapshot_steps(capsys, command) == [argv]

    def test_a_plain_capture_of_a_full_run_is_refused(self, tmp_path, monkeypatch, capsys, capture):
        _project(tmp_path, monkeypatch)
        assert bga_snapshot.main(["--", "bst", "build", "all.bst"]) == 0
        capsys.readouterr()
        code, _out, err = _said(capsys, ["compare", "@" + BASELINE, "@last"])
        assert code != 0 and "run_mode" in err, err


WRAPPED = 'command=./build.sh all.bst\nargv=["./build.sh", "all.bst"]\n'


class TestWhichRunsCarryTheFlag:
    @pytest.mark.parametrize("command", [["analyze", "@last"], ["whatif", "@last", "--element", "core.bst"]])
    @pytest.mark.parametrize(
        "mode, context, flag",
        [
            ("full", None, True),
            ("full", WRAPPED, True),
            ("incremental", None, False),
            ("unknown", None, False),
            ("incremental", "command=bst build all.bst\nfresh_cache: yes\n", True),
        ],
        ids=["full", "wrapper", "incremental", "unknown", "captured-fresh"],
    )
    def test_the_flag_follows_the_run(self, tmp_path, monkeypatch, capsys, mode, context, flag, command):
        _project(tmp_path, monkeypatch, mode, context)
        (argv,) = _snapshot_steps(capsys, command)
        assert ("--fresh-cache" in argv) is flag, argv
        assert bga_snapshot.create_parser().parse_args(argv[2:]).fresh_cache is flag

    def test_outside_a_store_there_is_no_capture_step(self, capsys):
        assert _snapshot_steps(capsys, ["analyze", str(MACRO)]) == []

    def test_the_builders_step_carries_it_beside_the_jobserver(self, tmp_path, monkeypatch):
        run = _project(tmp_path, monkeypatch) / ".bga" / "runs" / BASELINE / "run"
        pool = {"builders": 3, "max_jobs": 4, "jobserver": "auto", "configured": (4, 4, "off")}
        (first, *_) = next_steps.floors_steps(pool, str(run), {"targets": ["all.bst"]})
        assert first["argv"][:5] == ["bga", "snapshot", "--fresh-cache", "--jobserver", "auto"], first
        assert "mktemp" not in first["reason"] and "XDG_CACHE_HOME" not in first["reason"]

    @pytest.mark.parametrize("flags", [["--fresh-cache"], []], ids=["given", "not-given"])
    def test_the_capture_records_the_flag_only_when_given(self, tmp_path, monkeypatch, capture, flags):
        project = _project(tmp_path, monkeypatch)
        assert bga_snapshot.main([*flags, "--no-compare", "--", "bst", "build", "all.bst"]) == 0
        newest = sorted((project / ".bga" / "runs").iterdir())[-1]
        lines = (newest / "capture-context.txt").read_text(encoding="utf-8").splitlines()
        assert ("fresh_cache: yes" in lines) is bool(flags), lines
