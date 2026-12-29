"""`UX-2690`: a pull request's suite over N runners is the whole suite, once.

The plan is a partition of the tree's test files; `--shard` collects one share and stamps the plan's digest in
its junit; `--merge` refuses a missing, repeated or differently planned share, a file with no case and skips
past the suite's census; `ci.yml`'s shares, plan count and
merge count are one number, and `test` runs on a pull request only behind a green `suite`.
"""

import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

import pytest
import yaml

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))

import dev_shard

from tests.unit.test_a_run_red_for_another_reason_adopts_nothing import _holds, _status

JOBS = yaml.safe_load((REPO / ".github/workflows/ci.yml").read_text(encoding="utf-8"))["jobs"]


def test_every_test_file_is_in_exactly_one_share_and_the_shares_are_level():
    files = dev_shard.test_files()
    costs = {**dict.fromkeys(files, 1.0), **dict(zip(files, (90.0, 80.0, 40.0, 30.0, 20.0, 10.0), strict=False))}
    planned = dev_shard.plan(4, costs=costs)
    assert sorted(planned) == sorted(p.relative_to(REPO).as_posix() for p in (REPO / "tests").rglob("test_*.py"))
    loads = [sum(costs[f] for f, at in planned.items() if at == shard) for shard in (1, 2, 3, 4)]
    assert max(loads) - min(loads) <= 1.0, loads


def test_the_plan_ignores_the_order_files_and_costs_arrive_in():
    files, costs = ["b", "a", "d", "c"], {"a": 3.0, "d": 3.0}
    assert dev_shard.plan(2, files, costs) == dev_shard.plan(2, files[::-1], dict(reversed(costs.items())))


@pytest.mark.parametrize("text", ["0/4", "5/4", "4", "", "1/0", "-1/4"])
def test_a_share_that_names_no_shard_is_an_error(text):
    with pytest.raises(ValueError):
        dev_shard.parse(text)


def test_a_share_collects_its_files_and_no_other_and_stamps_the_plan(tmp_path):
    """The real hook over the real tree. 1/300 is the plan's own handful, so the collection is seconds."""
    report = tmp_path / "junit.xml"
    argv = ["tests", "--collect-only", "-q", "-p", "no:cacheprovider", "--shard", "200/300", f"--junitxml={report}"]
    done = subprocess.run([sys.executable, "-m", "pytest", *argv], cwd=REPO, capture_output=True, text=True)
    planned = dev_shard.plan(300)
    collected = {line.split("::")[0] for line in done.stdout.splitlines() if "::" in line}
    if not collected:  # `addopts = -v` against one `-q` prints the tree
        collected = {f for f in planned if re.search(rf"<Module {re.escape(pathlib.Path(f).name)}>", done.stdout)}
    assert collected == {f for f, at in planned.items() if at == 200}, done.stdout[-600:] + done.stderr[-600:]
    text = report.read_text(encoding="utf-8")
    assert f'name="{dev_shard.SHARD}" value="200/300"' in text
    assert f'name="{dev_shard.PLAN}" value="{dev_shard.digest(planned)}"' in text
    assert f'name="{dev_shard.SKIPS}" value="{{}}"' in text  # collected only, so nothing skipped


def _report(tmp_path, share, plan="p", skips="{}"):
    path = tmp_path / f"{len(list(tmp_path.iterdir()))}.xml"
    stamp = f'<property name="bga-shard" value="{share}"/><property name="bga-shard-plan" value="{plan}"/>'
    stamp += f"<property name='bga-shard-skips' value='{skips}'/>" if skips else ""
    case = f'<testcase classname="tests.unit.test_{share[0]}" name="t" time="1.5"/>'
    path.write_text(f"<testsuites><testsuite tests='1'><properties>{stamp}</properties>{case}</testsuite></testsuites>")
    return str(path)


@pytest.fixture(autouse=True)
def _two_files(request, monkeypatch):
    """The reports below stand for a tree of two test files."""
    if {"shares", "skips"} & set(request.fixturenames) or "one_report" in request.node.name:
        monkeypatch.setattr(dev_shard, "test_files", lambda: ["tests/unit/test_1.py", "tests/unit/test_2.py"])


def _merged(tmp_path, *shares):
    out = tmp_path / "out.xml"
    return dev_shard.main(["--merge", str(out), "--of", "2", *(_report(tmp_path, *s) for s in shares)]), out


def test_every_share_under_one_plan_is_one_report(tmp_path):
    code, out = _merged(tmp_path, ("1/2",), ("2/2",))
    assert code == 0
    assert re.findall(r'classname="([^"]+)"', out.read_text()) == ["tests.unit.test_1", "tests.unit.test_2"]


@pytest.mark.parametrize(
    "shares",
    [
        pytest.param([("1/2",)], id="one-missing"),
        pytest.param([("1/2",), ("1/2",)], id="one-twice"),
        pytest.param([("1/2",), ("2/3",)], id="another-count"),
        pytest.param([("1/2", "p"), ("2/2", "q")], id="two-plans"),
        pytest.param([], id="none"),
    ],
)
def test_a_set_that_is_not_the_whole_suite_is_refused(shares, tmp_path):
    code, out = _merged(tmp_path, *shares)
    assert code == 1 and not out.exists()


def test_a_file_no_share_reported_is_named(tmp_path, monkeypatch, capsys):
    """Four green stamped shards over a hole: what a `-k` or `--deselect` in PYTEST_ARGS would leave."""
    monkeypatch.setattr(dev_shard, "test_files", lambda: [f"tests/unit/test_{n}.py" for n in ("1", "2", "21")])
    code, out = _merged(tmp_path, ("1/2",), ("2/2",))
    assert code == 1 and not out.exists()
    assert "tests/unit/test_21.py has no case" in capsys.readouterr().err


@pytest.mark.parametrize(
    "skips, code",
    [
        pytest.param(('{"known": 5}', '{"known": 5}'), 0, id="at-the-cap"),
        pytest.param(('{"known": 5}', '{"known": 6}'), 1, id="past-it-only-as-one-suite"),
        pytest.param(("{}", '{"undeclared": 1}'), 1, id="undeclared"),
        pytest.param(("{}", ""), 1, id="no-census"),
    ],
)
def test_the_census_is_the_whole_suites(skips, code, tmp_path, monkeypatch):
    import conftest

    monkeypatch.setattr(conftest, "KNOWN_SKIP_REASONS", {"known": ("a reason measured at 2", 2)})
    assert _merged(tmp_path, ("1/2", "p", skips[0]), ("2/2", "p", skips[1]))[0] == code


def test_the_merge_runs_as_the_workflow_runs_it(tmp_path):
    """A process of its own: under pytest the repository is already importable, and the first CI run found it was not."""
    argv = ["tools/dev_shard.py", "--merge", str(tmp_path / "out.xml"), "--of", "1", _report(tmp_path, "1/1")]
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    done = subprocess.run([sys.executable, *argv], cwd=REPO, env=env, capture_output=True, text=True)
    lines = done.stderr.splitlines()
    assert done.returncode == 1 and len(lines) == len(dev_shard.test_files()), done.stderr[-600:]
    assert all(line.endswith("has no case in any shard") for line in lines)


def test_the_workflow_states_one_count():
    shards = JOBS["suite"]["strategy"]["matrix"]["shard"]
    count = len(shards)
    assert shards == list(range(1, count + 1))
    (share,) = [s["run"] for s in JOBS["suite"]["steps"] if "make test-shard" in s.get("run", "")]
    (merge,) = [s["run"] for s in JOBS["test"]["steps"] if "dev_shard.py --merge" in s.get("run", "")]
    assert "SHARD=${{ matrix.shard }}/${{ strategy.job-total }}" in share and JOBS["suite"]["strategy"].keys() == {
        "fail-fast",
        "matrix",
    }
    assert set(JOBS["suite"]["strategy"]["matrix"]) == {"shard"} and f"--of {count}" in merge


def test_every_shard_reads_the_one_record_commit_or_fails(tmp_path):
    (fetch,) = [s["run"] for s in JOBS["suite"]["steps"] if "dev_records.py fetch" in s.get("run", "")]
    assert "--at" in fetch and "needs.changes.outputs.records" in fetch and "||" not in fetch
    (read,) = [s["run"] for s in JOBS["changes"]["steps"] if s.get("id") == "records"]
    env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "GITHUB_OUTPUT": "/dev/null"}
    for argv in (["init", "-q"], ["remote", "add", "origin", str(tmp_path)]):  # a remote with no records branch
        subprocess.run(["git", *argv], cwd=tmp_path, check=True)
    assert subprocess.run(["git", "ls-remote", "origin"], cwd=tmp_path, capture_output=True).returncode == 0
    assert subprocess.run(["bash", "-e", "-c", read], cwd=tmp_path, env=env, capture_output=True).returncode != 0


@pytest.mark.parametrize(
    "event, suite, docs_only, runs",
    [
        ("pull_request", "success", "false", True),
        ("pull_request", "failure", "false", False),
        ("pull_request", "cancelled", "false", False),
        ("pull_request", "skipped", "false", False),
        ("pull_request", "skipped", "true", False),
        ("push", "skipped", "false", True),
    ],
)
def test_the_cell_reads_the_reports_only_behind_a_green_suite(event, suite, docs_only, runs):
    needs = {"changes": {"result": "success", "outputs": {"docs_only": docs_only}}, "suite": {"result": suite}}
    context = {"github": {"event_name": event}, "needs": needs}
    assert _holds(JOBS["test"]["if"], context, _status(["success", suite])) is runs


#: What adopts or prints a record, or runs on a label alone: none is a check of the diff.
UNGATED = re.compile(r"-adopt$|-publish$|^tier-reference$|^fdsdk-reading$|^gate$")


def _gate(results, event, docs_only):
    (step,) = JOBS["gate"]["steps"]
    needs = {k: {"result": v, "outputs": {}} for k, v in results.items()}
    needs["changes"]["outputs"] = {"docs_only": docs_only}
    env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "EVENT": event, "RESULTS": json.dumps(needs)}
    return subprocess.run(["bash", "-e", "-c", step["run"]], env=env, capture_output=True, text=True).returncode == 0


def test_the_gate_waits_for_every_check_and_runs_whatever_they_said():
    """`UX-2694`: branch protection requires this one name; a job it does not need is a check it cannot see."""
    assert set(JOBS["gate"]["needs"]) == {name for name in JOBS if not UNGATED.search(name)}
    assert JOBS["gate"]["if"] == "always()"


@pytest.mark.skipif(shutil.which("jq") is None, reason="jq not found on PATH")
@pytest.mark.parametrize(
    "event, docs_only",
    [("pull_request", "false"), ("pull_request", "true"), ("push", "false"), ("workflow_dispatch", "false")],
)
def test_the_gate_passes_the_lanes_own_skips_and_no_other(event, docs_only):
    """What each lane skips is read off the jobs' own `if:`; any further skip, a red and a cancel red the gate."""
    needs = {"changes": {"result": "success", "outputs": {"docs_only": docs_only}}}
    needs["suite"] = {"result": "success" if event == "pull_request" else "skipped"}
    context = {"github": {"event_name": event}, "needs": needs}
    wanted = {
        name: _holds(JOBS[name].get("if", "always()"), context, _status(["success"])) for name in JOBS["gate"]["needs"]
    }
    lane = {name: "success" if runs else "skipped" for name, runs in wanted.items()}
    assert _gate(lane, event, docs_only)
    wrongly_green = [
        (name, result)
        for name, runs in wanted.items()
        for result in ("skipped", "failure", "cancelled")
        if (runs or result != "skipped") and _gate({**lane, name: result}, event, docs_only)
    ]
    assert not wrongly_green
