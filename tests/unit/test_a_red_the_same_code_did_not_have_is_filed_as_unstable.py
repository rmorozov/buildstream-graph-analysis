"""UX-4181: a test that is red on main and green on the same code, in the same job, is recorded as unstable at once.

The same code is the run again, or the pull request when its tree is main's. Anything else stays a red that nothing
explains: another tree, another Python, another image."""

import json
import pathlib
import sys

import pytest
import yaml

from tests import actions_api

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))
import dev_junit_tail
import dev_red_ledger

ME = f"tests.unit.{pathlib.Path(__file__).stem}"
MY_FILE = ME.replace(".", "/") + ".py"
RED, GREEN, SKIPPED = {ME: "failure"}, {ME: None}, {ME: "skipped"}
PULL = {"number": 7, "created_at": "2026-01-02T00:00:00Z", "head": {"sha": "H", "ref": "lane"}}


@pytest.fixture
def api():
    return actions_api.Api(pull=PULL, trees={"M": "one tree", "H": "one tree"})


def _judged(api):
    catches, unstable = dev_red_ledger.Runs("o/r", "t", api.get, api.download).of_main("M", 1)
    return dev_red_ledger.files_of(catches), dev_red_ledger._by_file(unstable)


def test_red_on_main_and_green_on_the_pull_request_is_unstable(api):
    api.run(1, "M", "failure", [("junit-3.12", RED)])
    api.run(2, "H", "success", [("junit-3.12", GREEN)])
    assert _judged(api) == ([], {MY_FILE: "3.12, on the pull request"})


def test_green_when_run_again_is_unstable_whatever_the_pull_request_ran(api):
    api.trees["H"] = "another tree"
    api.run(1, "M", "failure", [("junit-3.11", RED), ("junit-3.11", GREEN)])
    assert _judged(api) == ([], {MY_FILE: "3.11, run again"})


@pytest.mark.parametrize(
    "tree, job, theirs",
    [
        ("another tree", "junit-3.12", GREEN),
        ("one tree", "junit-3.12", SKIPPED),
        ("one tree", "junit-3.12", {"tests.unit.test_other": None}),
        ("one tree", "junit-3.13", GREEN),
        ("one tree", "junit-bst-ubuntu-24.04", GREEN),
    ],
    ids=["another tree", "skipped there", "not run there", "another Python", "another image"],
)
def test_a_red_that_nothing_shows_green_is_no_flake(api, tree, job, theirs):
    api.trees["H"] = tree
    api.run(1, "M", "failure", [(job, RED)])
    api.run(2, "H", "success", [("junit-3.12", theirs)])
    assert _judged(api) == ([MY_FILE], {})


def test_red_again_is_no_flake_and_no_pull_request_is_no_evidence(api):
    api.pull = None
    api.run(1, "M", "failure", [("junit-3.12", RED), ("junit-3.12", RED)])
    assert _judged(api) == ([MY_FILE], {})


def test_a_red_of_one_python_is_named_beside_the_flake_of_another(api):
    api.run(1, "M", "failure", [("junit-3.12", RED), ("junit-3.13", RED)])
    api.run(2, "H", "success", [("junit-3.12", GREEN)])
    assert _judged(api) == ([MY_FILE], {MY_FILE: "3.12, on the pull request"})


def test_a_green_run_asks_nothing_about_the_pull_request(api):
    api.trees = None
    api.run(1, "M", "success", [("junit-3.12", GREEN)])
    assert _judged(api) == ([], {})


def _entry(run="1"):
    return dev_red_ledger.append_unstable([], {MY_FILE: "3.12, run again"}, "M" * 40, 9, run)


def test_a_run_is_recorded_once_and_is_no_catch():
    once = _entry()
    assert once == [{"file": MY_FILE, "sha": "M" * 40, "round": 9, "run": "1", "unstable": "3.12, run again"}]
    assert dev_red_ledger.append_unstable(once, {MY_FILE: "3.12, run again"}, "M" * 40, 9, "1") == once
    assert dev_red_ledger.last_catch(once) == {}
    both = dev_red_ledger.append(once, [MY_FILE], "M" * 40, 9)
    assert len(both) == 2 and dev_red_ledger.last_catch(both) == {MY_FILE: 9}


def test_the_list_names_each_run_and_a_file_with_no_open_row():
    ledger = (
        _entry()
        + _entry("2")
        + [{"file": "tests/unit/test_zz.py", "sha": "Z" * 40, "round": 9, "run": "3", "unstable": "x"}]
    )
    said = list(dev_red_ledger.said_unstable(ledger))
    assert said[0].startswith(f"{MY_FILE} - 2 time(s), ") and "UX-4181" in said[0]
    assert "run 1 at MMMMMMMMM: green in 3.12, run again" in said[1] and "run 2 " in said[2]
    assert said[3] == "tests/unit/test_zz.py - 1 time(s), NO OPEN ROW"


def test_the_next_reds_log_names_the_runs_it_was_unstable_in(tmp_path):
    (tmp_path / "ledger.json").write_text(json.dumps(_entry("52") + [{"file": MY_FILE, "sha": "x", "round": 8}]))
    name = pathlib.PurePath(MY_FILE).name
    runs = dev_junit_tail.unstable_runs(tmp_path / "ledger.json")
    assert runs == {name: ["52"]} and dev_junit_tail.unstable_runs(tmp_path / "none.json") == {}
    assert list(dev_junit_tail.said_of({name: (["UX-1"], []), "test_b.py": ([], [])}, runs)) == [
        f"{name} - open: UX-1; unstable before, in run 52",
        "test_b.py - no row names it",
    ]


class TestTheWorkflow:
    JOBS = yaml.safe_load((REPO / ".github/workflows/ci.yml").read_text(encoding="utf-8"))["jobs"]

    def test_the_ledgers_job_runs_on_a_red_main_after_each_job_it_reads(self):
        job = self.JOBS["red-ledger-adopt"]
        assert ".result" not in job["if"] and "!cancelled()" in job["if"], "a red run is what it is for"
        assert {"test", "bst-tests"} <= set(job["needs"])
        runs = [str(step.get("run", "")) for step in job["steps"]]
        assert any("--from-run ${{ github.run_id }}" in run for run in runs)

    @pytest.mark.parametrize("name", ["test", "bst-tests"])
    def test_each_cell_keeps_a_report_of_its_own_name(self, name):
        job = self.JOBS[name]
        (axis,) = job["strategy"]["matrix"]
        kept = [step for step in job["steps"] if str(step.get("with", {}).get("path", "")).endswith("/junit.xml")]
        assert [step["if"] for step in kept] == ["always()"]
        assert kept[0]["with"]["name"].startswith("junit-") and f"matrix.{axis} " in kept[0]["with"]["name"]
