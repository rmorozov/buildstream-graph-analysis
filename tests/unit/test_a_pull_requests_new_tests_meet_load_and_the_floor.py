"""UX-2410: a test file a pull request adds first meets load and the floor Python.

Three claims: the selection is the diff's own test files and the importers of a
changed `tests/` helper, never a fan-out; `ci.yml`'s `new-tests` job holds on a
pull request alone, on `requires-python`'s floor, calling the tool; the tool runs
its sessions beside burners derived from `os.cpu_count()`, reaped whatever
happens, and stops at the first red or the deadline.
"""

import os
import pathlib
import re
import subprocess
import sys

import pytest
import yaml

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))

import dev_new_tests

from tests.unit.test_a_run_red_for_another_reason_adopts_nothing import _holds, _status

WORKFLOW = REPO / ".github" / "workflows" / "ci.yml"
MINTED = "tests/unit/test_a_minted_pools_books_hold_under_every_fault.py"
#: 595bb5f85 changed the helper alone; the test beside it came in the same commit.
FIX_595BB5F85 = ["docs/backlog/scenarios/UX-2040-x.md", "tests/minted_fault.py"]


def _job():
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["new-tests"]


def _on(event, docs_only):
    context = {"github": {"event_name": event}, "needs": {"changes": {"outputs": {"docs_only": docs_only}}}}
    return _holds(_job()["if"], context, _status([]))


class TestTheSelectionIsTheDiffsOwn:
    def test_a_helper_alone_selects_the_test_importing_it(self):
        """The helper-import edge: UX-2181's bug came in through `tests/minted_fault.py` alone."""
        assert MINTED in dev_new_tests.selection(FIX_595BB5F85)

    def test_a_changed_test_file_selects_itself(self):
        assert dev_new_tests.selection([MINTED]) == [MINTED]

    def test_a_deleted_test_file_selects_nothing(self):
        assert dev_new_tests.selection(["tests/unit/test_a_file_no_commit_ever_added.py"]) == []

    def test_a_conftest_only_diff_is_no_fan_out(self):
        assert dev_new_tests.selection(["tests/conftest.py"]) == []
        assert dev_new_tests.selection(["tests/conftest.py", MINTED]) == [MINTED]

    def test_a_changed_module_names_no_test(self):
        assert (
            dev_new_tests.selection(["bga/viewer/part_first.js", "tools/dev_touching.py", "docs/guides/cli.md"]) == []
        )

    def test_the_list_mode_prints_the_selection(self, capsys):
        import io

        assert dev_new_tests.main(["--list"], stdin=io.StringIO(MINTED + "\n")) == 0
        assert capsys.readouterr().out.split() == [MINTED]


class TestTheJobHolds:
    @pytest.mark.parametrize(
        "event, docs_only, runs",
        [("pull_request", "false", True), ("push", "false", False), ("pull_request", "true", False)],
    )
    def test_it_holds_on_a_pull_request_that_is_not_docs_only(self, event, docs_only, runs):
        assert _on(event, docs_only) is runs

    def test_it_runs_on_requires_pythons_floor_as_a_literal(self):
        floor = re.search(r'requires-python\s*=\s*"[>=~^]*\s*(\d+\.\d+)', (REPO / "pyproject.toml").read_text())[1]
        setups = [s for s in _job()["steps"] if str(s.get("uses", "")).startswith("actions/setup-python")]
        assert [s["with"]["python-version"] for s in setups] == [floor]
        assert "matrix." not in str(_job()["steps"]) and "fromJSON" not in str(_job())

    def test_three_hosts_repeat_as_often_as_one_did(self):
        """`UX-2693`: the wall is a third, the repeats are not: 3 hosts x 10, 3 x 7 min, against 30 and 20 min."""
        hosts = len(_job()["strategy"]["matrix"]["host"])
        (call,) = [s["run"] for s in _job()["steps"] if "dev_new_tests.py" in s.get("run", "")]
        repeats, deadline = (int(re.search(rf"--{name} (\d+)", call)[1]) for name in ("repeats", "deadline"))
        assert _job()["strategy"]["fail-fast"] is False
        assert hosts * repeats >= dev_new_tests.REPEATS and hosts * deadline >= dev_new_tests.DEADLINE_MIN

    def test_it_calls_the_tool_under_the_cgroup_wrapper_on_the_whole_history(self):
        steps = _job()["steps"]
        assert any(s.get("with", {}).get("fetch-depth") == 0 for s in steps)
        (call,) = [s["run"] for s in steps if "dev_new_tests.py" in s.get("run", "")]
        assert "set -o pipefail" in call
        assert "git diff --name-only --diff-filter=d HEAD^1" in call
        assert re.search(r"tools/ci_lab_cgroup\.sh\s+python tools/dev_new_tests\.py --run", call)

    def test_it_installs_what_the_test_job_does(self):
        test = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["test"]
        for needle in ("pip install", "strace", "dev_records.py fetch", "apparmor_restrict_unprivileged_userns"):
            assert any(needle in s.get("run", "") for s in test["steps"]), needle
            assert any(needle in s.get("run", "") for s in _job()["steps"]), needle


@pytest.fixture
def sessions(monkeypatch):
    """Scripted pytest sessions; the burners it saw, to read after the run."""
    seen = {"files": [], "burners": []}
    verdicts = []
    real_burn = dev_new_tests._burn

    def burn(count, into):
        seen["burners"] = into
        real_burn(count, into)

    def session(files):
        seen["files"].append(list(files))
        assert all(b.poll() is None for b in seen["burners"]), "a burner was not running during the session"
        return verdicts.pop(0) if verdicts else 0

    monkeypatch.setattr(dev_new_tests, "_burn", burn)
    monkeypatch.setattr(dev_new_tests, "_session", session)
    seen["script"] = verdicts
    return seen


class TestTheRun:
    @pytest.mark.parametrize("cpus, burners", [(4, 6), (3, 5), (1, 2), (64, 96)])
    def test_the_burners_derive_from_cpu_count(self, monkeypatch, cpus, burners):
        monkeypatch.setattr(dev_new_tests.os, "cpu_count", lambda: cpus)
        assert dev_new_tests.burner_count() == burners

    def test_it_repeats_n_times_beside_burners_it_reaps(self, sessions, capsys):
        assert dev_new_tests.run([MINTED], repeats=3, burners=2) == 0
        assert len(sessions["files"]) == 3 and len(sessions["burners"]) == 2
        assert all(b.poll() is not None for b in sessions["burners"])
        assert "3 of 3 run(s) managed" in capsys.readouterr().out

    def test_the_default_burner_count_is_the_derived_one(self, sessions, monkeypatch):
        monkeypatch.setattr(dev_new_tests.os, "cpu_count", lambda: 1)
        dev_new_tests.run([MINTED], repeats=1)
        assert len(sessions["burners"]) == 2

    def test_it_stops_at_the_first_red_and_says_so(self, sessions, capsys):
        sessions["script"].extend([0, 0, 1, 0])
        assert dev_new_tests.run([MINTED], repeats=10, burners=1) == 1
        assert len(sessions["files"]) == 3
        assert "3 of 10 run(s) managed" in capsys.readouterr().out

    def test_a_deadline_already_past_still_runs_once(self, sessions):
        assert dev_new_tests.run([MINTED], repeats=10, deadline_min=0, burners=0) == 0
        assert len(sessions["files"]) == 1

    def test_a_session_that_raises_still_reaps_the_burners(self, sessions, monkeypatch):
        def boom(files):
            raise KeyboardInterrupt

        monkeypatch.setattr(dev_new_tests, "_session", boom)
        with pytest.raises(KeyboardInterrupt):
            dev_new_tests.run([MINTED], repeats=2, burners=2)
        assert all(b.poll() is not None for b in sessions["burners"])

    def test_the_session_is_one_xdist_pytest_over_the_files(self, monkeypatch):
        seen = {}

        def fake(argv, **kw):
            seen.update(argv=argv, env=kw.get("env"))
            return subprocess.CompletedProcess(argv, 0)

        monkeypatch.setattr(subprocess, "run", fake)
        monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)
        assert dev_new_tests._session([MINTED]) == 0
        argv = seen["argv"]
        assert argv[1:3] == ["-m", "pytest"] and argv[-1] == MINTED
        assert argv[argv.index("-n") : argv.index("-n") + 2] == ["-n", "auto"] and "no:cacheprovider" in argv
        assert argv[argv.index("-m", 3) + 1] == "not lab_root"

    def test_a_nested_pytest_inherits_no_file_list(self, monkeypatch):
        seen = {}

        def fake(argv, **kw):
            seen.update(env=kw.get("env"))
            return subprocess.CompletedProcess(argv, 0)

        monkeypatch.setattr(subprocess, "run", fake)
        monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)
        dev_new_tests._session([MINTED])
        env = seen["env"] if seen["env"] is not None else os.environ
        assert MINTED not in env.get("PYTEST_ADDOPTS", "")

    def test_a_signal_mid_spawn_still_reaps_what_started(self, monkeypatch):
        started = []
        real_popen = subprocess.Popen

        def popen(*a, **kw):
            if len(started) == 1:
                raise SystemExit(143)
            started.append(real_popen(*a, **kw))
            return started[-1]

        monkeypatch.setattr(subprocess, "Popen", popen)
        with pytest.raises(SystemExit):
            dev_new_tests.run([MINTED], repeats=1, burners=3)
        assert started and all(b.poll() is not None for b in started)
