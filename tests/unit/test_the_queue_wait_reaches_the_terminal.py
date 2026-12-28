"""UX-3731: the wait before a build started is printed where its duration is."""

import json
import pathlib
import shutil

import pytest

from bga import schemas
from bga.cli import main

REPO = pathlib.Path(__file__).resolve().parents[2]
RUN = REPO / "tests/fixtures/macro_micro/run"
WAIT_US = 665_000_000


@pytest.fixture
def project(tmp_path):
    """Two captures; the seam is each test's to write."""
    (tmp_path / "project.conf").write_text("name: p\nmin-version: 2.0\n")
    for stamp in ("20260301T000000Z", "20260302T000000Z"):
        shutil.copytree(RUN, tmp_path / ".bga/runs" / stamp / "run")
    return tmp_path


def _tell(project, stamp, waited):
    path = project / ".bga/runs" / stamp / "run/run-context.json"
    context = json.loads(path.read_text())
    context["queue_seam"] = {"queue_wait_us": waited}
    path.write_text(json.dumps(context))


def _said(capsys, *argv):
    assert main([str(a) for a in argv]) == 0
    return capsys.readouterr().out


def test_the_list_prints_each_builds_time_and_its_wait(project, capsys):
    _tell(project, "20260302T000000Z", WAIT_US)
    first, last = [
        row for row in _said(capsys, "snapshot", "--project", project, "--list").splitlines() if "Z  " in row
    ]
    listed = json.loads(_said(capsys, "snapshot", "--project", project, "--list", "--format", "json"))["snapshots"]
    for row, stored in zip((first, last), listed):
        assert f"build {stored['total_duration_us'] / 1e6:.1f}s" in row, row
    assert "queued 665.0s" in last and "queued" not in first


@pytest.mark.parametrize("waited, asked", [(None, True), (0, False)])
def test_a_store_with_no_wait_says_how_to_record_one(project, capsys, waited, asked):
    _tell(project, "20260302T000000Z", waited)
    said = _said(capsys, "snapshot", "--project", project, "--list")
    assert ("not recorded. Set BGA_REQUESTED_AT" in said) == asked, said
    assert ("queued 0.0s" in said) == (not asked), said


def test_the_report_prints_the_wait_apart_from_the_duration(project, capsys):
    run = project / ".bga/runs/20260302T000000Z/run"
    before = _said(capsys, "analyze", run)
    assert "Queue Wait" not in before
    _tell(project, "20260302T000000Z", WAIT_US)
    after = _said(capsys, "analyze", run).splitlines()
    at = next(i for i, row in enumerate(after) if row.startswith("Total Duration: "))
    assert after[at] in before.splitlines(), "the wait moved the duration"
    assert after[at + 1].startswith("Queue Wait: 665.0s ")


def test_the_json_publishes_it_and_the_schema_names_its_unit(project, capsys):
    run = project / ".bga/runs/20260302T000000Z/run"
    for told in (None, 0, WAIT_US):
        _tell(project, "20260302T000000Z", told)
        document = json.loads(_said(capsys, "analyze", run, "--format", "json-brief"))
        assert document["run_instance"].get("queue_wait_us") == told
    declared = schemas.schema(schemas.ANALYZE)["properties"]["run_instance"]["properties"]
    assert declared["queue_wait_us"][schemas.QUANTITY] == "duration_us"


@pytest.mark.parametrize(
    "seam",
    [
        "junk",
        {"queue_wait_us": "665000000"},
        {"queue_wait_us": float("nan")},
        {"queue_wait_us": -5},
        {"queue_wait_us": 10**310},
        None,
    ],
)
def test_a_record_that_holds_no_wait_is_an_absence(project, capsys, seam):
    path = project / ".bga/runs/20260302T000000Z/run/run-context.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), "queue_seam": seam}))
    assert "Queue Wait" not in _said(capsys, "analyze", path.parent)
    said = _said(capsys, "snapshot", "--project", project, "--list")
    assert "queued" not in said and "Wait in the queue: not recorded" in said


def test_a_request_later_than_the_start_is_named(project, capsys):
    path = project / ".bga/runs/20260302T000000Z/run/run-context.json"
    seam = {"queue_wait_us": None, "absent_reason": "request_after_start"}
    path.write_text(json.dumps({**json.loads(path.read_text()), "queue_seam": seam}))
    assert "asked for later than it started" in _said(capsys, "snapshot", "--project", project, "--list")


def test_a_damaged_clock_does_not_stop_the_list(project, capsys):
    path = project / ".bga/runs/20260302T000000Z/run/run-context.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), "wall_clock": {"start_us": 0, "end_us": 10**310}}))
    rows = [r for r in _said(capsys, "snapshot", "--project", project, "--list").splitlines() if "Z  " in r]
    assert ["build " in row for row in rows] == [True, False]


@pytest.mark.parametrize("bad", [10**310, -1_000_000, True, "9"])
def test_a_damaged_tail_leaves_the_valid_duration(project, capsys, bad):
    snapshot = project / ".bga/runs/20260302T000000Z"
    (snapshot / "tail.json").write_text(json.dumps({"build_wall_us": bad, "phases": [{"wall_us": 10**310}]}))
    [row] = [
        r for r in _said(capsys, "snapshot", "--project", project, "--list").splitlines() if "20260302T000000Z  " in r
    ]
    assert "K  build 46.1s  @last" in row, row
