"""UX-4162: seven messages that named the wrong thing, each on the case that printed it."""

import os
import pathlib
import shlex
import subprocess
import sys

import pytest

from bga import cli
from bga.exceptions import EXIT_MISMATCHED_RUNS, EXIT_REGRESSION
from tests.unit.test_build_failure_visibility import _args, _comparison
from tests.unit.test_snapshot_store_management import _snapshot
from tests.unit.test_the_exit_table_derives_from_the_codes import _exit_code_rows
from tools.bga_snapshot import _prune

REPO = pathlib.Path(__file__).resolve().parents[2]
MACRO = REPO / "tests/fixtures/macro_micro"


def _bga(*argv, cwd=REPO):
    return subprocess.run(
        [sys.executable, "-c", "import sys; from bga.cli import main; sys.exit(main())", *map(str, argv)],
        cwd=cwd,
        env={**os.environ, "PYTHONPATH": str(REPO)},
        capture_output=True,
        text=True,
    )


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "project.conf").write_text("name: p\nmin-version: 2.0\n", encoding="utf-8")
    return str(root)


def test_the_exit_table_gives_a_failed_build_the_code_it_exits_with():
    code = cli._compare_exit_code(_args(), _comparison(failed_runs=["candidate"]))
    rows = _exit_code_rows()
    assert code == EXIT_MISMATCHED_RUNS
    assert "build-failure gate" in rows[code] and "build-failure gate" not in rows[EXIT_REGRESSION]


@pytest.mark.parametrize("log", [True, False], ids=["log beside it", "no log"])
def test_timeline_offers_the_folder_around_a_run_only_where_it_opens(tmp_path, log):
    run = tmp_path / "snap" / "extracted"  # a folder named `run` is read as its snapshot already
    run.mkdir(parents=True)
    (run / "graph.json").write_text("{}", encoding="utf-8")
    if log:
        (tmp_path / "snap" / "build.log").write_text("", encoding="utf-8")
    said = _bga("timeline", run, "-o", tmp_path / "t.json")
    assert said.returncode == 2, said
    assert (f"try {tmp_path / 'snap'}." in said.stderr) is log, said.stderr
    assert (f"{tmp_path / 'snap'} holds no build.log either" in said.stderr) is not log, said.stderr


def test_prune_names_the_newest_finished_build_as_that(project, capsys):
    _snapshot(project, "01")
    _snapshot(project, "02", failed=["a.bst"])
    _snapshot(project, "03", failed=["a.bst"])
    _snapshot(project, "00")
    _prune(project, keep=1, older_than=None, dry_run=False)
    kept = [line for line in capsys.readouterr().out.splitlines() if line.startswith("kept ")]
    assert kept[0] == "kept 02, 03 - @last/@prev, which the next comparison needs"
    assert kept[1] == "kept 01 - the newest build that finished, which the next build is compared with"


def test_prune_of_two_finished_builds_names_no_third(project, capsys):
    for name in ("01", "02", "03"):
        _snapshot(project, name)
    _prune(project, keep=1, older_than=None, dry_run=False)
    assert "newest build that finished" not in capsys.readouterr().out


def test_the_joint_order_names_the_edges_it_comes_after():
    said = _bga("analyze", MACRO / "run", "--plane2", MACRO / "plane2.json").stdout
    step = next(line for line in said.splitlines() if "start with core.bst" in line)
    assert step.strip() == "-> After the never-read build edges, start with core.bst, then the rest."
    assert "those edges" not in said.split("start with core.bst")[0]


def test_the_printed_load_command_runs_as_pasted(project, tmp_path):
    _snapshot(project, "20260901T000000Z")
    (tmp_path / "nights").mkdir()
    out = _bga("bundle", "--export", "@last", "-o", "../nights/N 1", cwd=project)
    assert out.returncode == 0, out
    printed = next(line.split(": ", 1)[1] for line in out.stdout.splitlines() if "load it with" in line)
    name, *argv = shlex.split(printed)
    assert name == "bga"
    other = tmp_path / "other"
    other.mkdir()
    (other / "project.conf").write_text("name: p\nmin-version: 2.0\n", encoding="utf-8")
    loaded = _bga(*argv, cwd=other)
    assert loaded.returncode == 0, loaded


def test_the_band_counts_its_other_runs_in_order(tmp_path):
    from tests.unit.test_the_band_comes_from_the_class import SECOND, _compare, _store

    _project, baseline, candidate = _store(tmp_path, [], candidate_us=130 * SECOND)
    _code, output = _compare(baseline, candidate, "--band-from-class")
    assert "this store holds 0 other runs of that class" in output, output


@pytest.mark.parametrize("command", ["analyze", "compare"])
def test_an_error_is_printed_once_and_kept_in_the_log_file(tmp_path, command):
    log = tmp_path / "log"
    broken = tmp_path / "run"
    broken.mkdir()
    for name in ("graph.json", "trace.json", "run-context.json"):
        (broken / name).write_text("{", encoding="utf-8")
    argv = {
        "analyze": ["analyze", MACRO / "run", "--reader", "recipe-author", "--format", "json"],
        "compare": ["compare", MACRO / "run", broken],
    }[command]
    said = _bga(*argv, "--log-file", log)
    reason = {"analyze": "--reader restricts the text report", "compare": "Malformed input"}[command]
    assert said.returncode == 2, said
    assert said.stderr.count(reason) == 1 and "ERROR bga.cli" not in said.stderr, said.stderr
    assert "ERROR bga.cli" in log.read_text(encoding="utf-8")
