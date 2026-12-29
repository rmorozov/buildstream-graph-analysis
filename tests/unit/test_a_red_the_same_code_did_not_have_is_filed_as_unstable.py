"""UX-4181: a test that is red on main and green on the same code, in the same job, is recorded as unstable at once.

The same code is the run again, or the pull request's run whose report names main's tree. Anything else stays a red that nothing
explains: another tree, another Python, another image."""

import fnmatch
import io
import json
import pathlib
import re
import subprocess
import sys

import pytest
import yaml

from tests import actions_api

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))
import dev_junit_tail
import dev_red_ledger
import dev_shard

ME = f"tests.unit.{pathlib.Path(__file__).stem}"
MY_FILE = ME.replace(".", "/") + ".py"
RED, GREEN, SKIPPED = {ME: "failure"}, {ME: None}, {ME: "skipped"}
PULL = {"number": 7, "created_at": "2026-01-02T00:00:00Z", "head": {"sha": "H", "ref": "lane", "repo": {"id": 1}}}


@pytest.fixture
def api():
    return actions_api.Api(pull=PULL, trees={"M": "one tree"})


def _judged(api):
    catches, unstable = dev_red_ledger.Runs("o/r", "t", api.get, api.download).of_main("M", 1)
    return dev_red_ledger.files_of(catches), dev_red_ledger._by_file(unstable)


def test_red_on_main_and_green_on_the_pull_request_is_unstable(api):
    api.run(1, "M", "failure", [("junit-3.12", RED)])
    api.run(2, "H", "success", [("junit-3.12", GREEN)], tree="one tree")
    assert _judged(api) == ([], {MY_FILE: "3.12, on the pull request"})


def test_green_when_run_again_is_unstable_whatever_the_pull_request_ran(api):
    api.run(1, "M", "failure", [("junit-3.11", RED), ("junit-3.11", GREEN)])
    assert _judged(api) == ([], {MY_FILE: "3.11, run again"})


@pytest.mark.parametrize(
    "tree, job, theirs",
    [
        ("another tree", "junit-3.12", GREEN),
        ("", "junit-3.12", GREEN),
        ("one tree", "junit-3.12", SKIPPED),
        ("one tree", "junit-3.12", {"tests.unit.test_other": None}),
        ("one tree", "junit-3.13", GREEN),
        ("one tree", "junit-bst-ubuntu-24.04", GREEN),
    ],
    ids=["another tree", "no tree said", "skipped there", "not run there", "another Python", "another image"],
)
def test_a_red_that_nothing_shows_green_is_no_flake(api, tree, job, theirs):
    api.run(1, "M", "failure", [(job, RED)])
    api.run(2, "H", "success", [("junit-3.12", theirs)], tree=tree)
    assert _judged(api) == ([MY_FILE], {})


def test_every_report_of_an_artifact_is_read(api):
    """`bst-tests` keeps two: the pinned tier's, and that of what it runs next."""
    api.run(1, "M", "failure", [("junit-bst-ubuntu-24.04", RED)])
    api.run(2, "H", "success", [("junit-bst-ubuntu-24.04", [GREEN, {"tests.unit.test_other": None}])], tree="one tree")
    assert _judged(api) == ([], {MY_FILE: "bst-ubuntu-24.04, on the pull request"})


def test_red_again_is_no_flake_and_no_pull_request_is_no_evidence(api):
    api.pull = None
    api.run(1, "M", "failure", [("junit-3.12", RED), ("junit-3.12", RED)])
    assert _judged(api) == ([MY_FILE], {})


def test_a_red_of_one_python_is_named_beside_the_flake_of_another(api):
    api.run(1, "M", "failure", [("junit-3.12", RED), ("junit-3.13", RED)])
    api.run(2, "H", "success", [("junit-3.12", GREEN)], tree="one tree")
    assert _judged(api) == ([MY_FILE], {MY_FILE: "3.12, on the pull request"})


def test_a_green_run_asks_nothing_about_the_pull_request(api):
    api.trees = None
    api.run(1, "M", "success", [("junit-3.12", GREEN)])
    assert _judged(api) == ([], {})


def test_mains_reds_and_what_was_run_again_are_looked_back_at(api):
    api.run(1, "M", "failure", [], branch="main")
    api.run(2, "N", "success", [], branch="main")
    api.run(3, "O", None, [], branch="main", attempt=2)  # the reader's own run, still going
    api.run(4, "P", "cancelled", [], branch="main")
    api.run(5, "H", "failure", [])
    assert dev_red_ledger.Runs("o/r", "t", api.get).suspects() == [("M", 1), ("O", 3), ("P", 4)]


def test_the_command_writes_the_entry_of_each_run(api, tmp_path, monkeypatch, capsys):
    api.run(1, "M", "failure", [("junit-3.12", RED)], branch="main")
    api.run(2, "H", "success", [("junit-3.12", GREEN)], tree="one tree")
    api.run(3, "M", "failure", [("junit-3.13", RED)], branch="main")
    whole = dev_red_ledger.Runs
    monkeypatch.setattr(dev_red_ledger, "Runs", lambda _repo, token: whole("o/r", token, api.get, api.download))
    monkeypatch.setattr(dev_red_ledger, "LEDGER", tmp_path / "ledger.json")
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    for _turn in range(2):
        assert dev_red_ledger.main(["--from-main", "--repo", "o/r"]) == 0
    (entry,) = json.loads((tmp_path / "ledger.json").read_text())
    assert (entry["file"], entry["sha"], entry["run"]) == (MY_FILE, "M", 1)
    said = capsys.readouterr().out
    assert f"::warning::{MY_FILE} is unstable" in said and f"{MY_FILE}: red in run 3, and nothing" in said


def test_a_run_that_had_no_records_is_not_read_and_its_entries_go(api, tmp_path, monkeypatch, capsys):
    """UX-4185: 42 tests red for want of a file say nothing of the tests; the run after it takes out what was written."""
    api.run(1, "M", "failure", [("junit-3.12", RED), ("junit-3.12", GREEN)], branch="main")
    api.run(2, "M", "failure", [("junit-3.12", RED), ("junit-3.12", GREEN)], branch="main")
    whole, path = dev_red_ledger.Runs, tmp_path / "ledger.json"
    monkeypatch.setattr(dev_red_ledger, "Runs", lambda _repo, token: whole("o/r", token, api.get, api.download))
    monkeypatch.setattr(dev_red_ledger, "LEDGER", path)
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    caught = {"file": "tests/unit/test_c.py", "sha": "M", "round": 1}
    path.write_text(json.dumps([caught]))
    said = []
    for no_evidence in ({}, {1: "no records"}):
        monkeypatch.setattr(dev_red_ledger, "NO_EVIDENCE", no_evidence)
        assert dev_red_ledger.main(["--from-main", "--repo", "o/r"]) == 0
        said.append([entry.get("run") for entry in json.loads(path.read_text())])
    assert said == [[None, 1, 2], [None, 2]]
    assert "0 red file(s) recorded for main, 1 dropped" in capsys.readouterr().out


def test_a_report_names_the_tree_its_tests_ran_on(tmp_path):
    """A pull request's run tests its head merged with the base of that moment, which nothing else on GitHub says."""
    out = tmp_path / "junit.xml"
    asked = [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "-p",
        "no:cacheprovider",
        "--collect-only",
        f"--junitxml={out}",
        MY_FILE,
    ]
    subprocess.run(asked, cwd=REPO, check=True, capture_output=True)
    git = ["git", "-C", str(REPO), "rev-parse", "HEAD^{tree}"]
    tree = subprocess.run(git, check=True, capture_output=True, text=True).stdout.strip()
    assert dev_red_ledger.tested(out, tree) and not dev_red_ledger.tested(out, "another")
    whole, _cases, _skips, _wrong = dev_shard.merge([out, out], 2, [])
    assert dev_red_ledger.tested(io.BytesIO(whole), tree)
    mixed = whole.replace(tree.encode(), b"another", 1)
    assert not dev_red_ledger.tested(io.BytesIO(mixed), tree)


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

    def test_the_ledgers_job_reads_main_before_it_publishes(self):
        """It runs on a green main alone (`UX-1115`), so it looks back; a red job run again to green starts it as well."""
        runs = [str(step.get("run", "")) for step in self.JOBS["red-ledger-adopt"]["steps"]]
        assert runs.index("python tools/dev_red_ledger.py --from-main") < runs.index(
            "python tools/dev_records.py publish"
        )

    @pytest.mark.parametrize("name", ["test", "bst-tests"])
    def test_each_cell_keeps_a_report_of_its_own_name(self, name):
        job = self.JOBS[name]
        (axis,) = job["strategy"]["matrix"]
        kept = [step for step in job["steps"] if str(step.get("with", {}).get("name", "")).startswith("junit-")]
        assert [step["if"] for step in kept] == ["always()"]
        assert f"matrix.{axis} " in kept[0]["with"]["name"]

    @pytest.mark.parametrize("name, apart", [("suite", 0), ("test", 1), ("bst-tests", 1)])
    def test_every_report_a_job_writes_is_kept(self, name, apart):
        """`junit.xml` is one step's an event; `apart` reports are of a step beside it: the root cells, the pinned tier."""
        written, kept = self._reports(name)
        assert len(set(written) - {"${{ runner.temp }}/junit.xml"}) == apart
        assert all(fnmatch.fnmatchcase(path, kept) for path in written)

    def test_no_other_job_writes_a_report(self):
        assert [name for name in self.JOBS if self._reports(name)[0]] == ["suite", "test", "bst-tests"]

    def _reports(self, name):
        steps = self.JOBS[name].get("steps", ())
        given = [step.get("with", {}) for step in steps]
        written = "".join(str(step.get("run", "")) for step in steps)
        kept = [str(each["path"]) for each in given if str(each.get("name", "")).startswith("junit-")]
        return re.findall(r'--junitxml="?(\$\{\{ runner\.temp \}\}/[^"\s]+)', written), "".join(kept)
