"""UX-3226: the worth beside `notparallel` is the element taking no time, and its line says so with the CPU floor."""

import json
import pathlib
import shutil

import pytest

from bga import cli
from bga.correlate import correlate
from bga.ingest.models import TaskKey, TaskKind, TaskSpan

FIXTURE = pathlib.Path(__file__).resolve().parents[1] / "fixtures/macro_micro"
CPU_US = json.loads((FIXTURE / "plane2.json").read_text(encoding="utf-8"))["cpu_time"]["per_element"]["core.bst"][
    "cpu_us"
]
BOUND = ". That worth is an upper bound, core.bst taking no time"


def _steps(tmp_path, capsys, context=None, cpu_us=CPU_US, total_cpu_us=None):
    """`correlate`'s recommendations by element, over the fixture with `context` and core's CPU replaced."""
    run = tmp_path / "run"
    shutil.copytree(FIXTURE / "run", run)
    path = run / "run-context.json"
    path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), **(context or {})}), encoding="utf-8")
    report = json.loads((FIXTURE / "plane2.json").read_text(encoding="utf-8"))
    report["cpu_time"]["per_element"]["core.bst"]["cpu_us"] = cpu_us
    report["cpu_time"]["total_cpu_us"] = total_cpu_us or report["cpu_time"]["total_cpu_us"]
    (tmp_path / "plane2.json").write_text(json.dumps(report), encoding="utf-8")
    assert cli.main(["correlate", str(run), str(tmp_path / "plane2.json"), "--format", "json"]) == 0
    found = json.loads(capsys.readouterr().out)["actionable"]
    return {row["element"]: {step["id"]: step for step in row["recommendations"]} for row in found}


def _pinned(tmp_path, capsys, **kwargs):
    return _steps(tmp_path, capsys, **kwargs)["core.bst"]["pinned-to-one-job"]


def test_the_line_says_upper_bound_and_gives_cpu_over_the_cores(tmp_path, capsys):
    step = _pinned(tmp_path, capsys)
    floor = f"{CPU_US / 4 / 1e6:.1f} s"
    assert floor == "4.1 s"
    sentence = (
        f"{BOUND}: core.bst would still take at least {floor} "
        "(16.4 s of measured CPU over the host's 4 cores), against 19.1 s now"
    )
    assert step["text"].endswith(sentence)
    assert step["note"].endswith(sentence), "the element's card carries the note, so it carries the bound"


def test_on_one_core_the_floor_is_the_cpu_itself(tmp_path, capsys):
    # the run's CPU held to core's, or one core's floor fills the build (UX-3418)
    text = _pinned(tmp_path, capsys, context={"host_cpu_count": 1}, total_cpu_us=CPU_US)["text"]
    assert text.endswith("at least 16.4 s (16.4 s of measured CPU over the host's 1 core), against 19.1 s now")


@pytest.mark.parametrize(
    "kwargs",
    [{"context": {"host_cpu_count": None}}, {"cpu_us": 0}, {"cpu_us": 999_000_000}],
    ids=["no-core-count", "no-cpu", "more-cpu-than-the-host-holds"],
)
def test_with_no_floor_to_give_it_stops_at_the_bound(tmp_path, capsys, kwargs):
    assert _pinned(tmp_path, capsys, **kwargs)["text"].endswith(BOUND)


def test_only_the_pinned_line_carries_it(tmp_path, capsys):
    rows = _steps(tmp_path, capsys)
    carrying = [(uid, i) for uid, steps in rows.items() for i, step in steps.items() if "upper bound" in step["text"]]
    assert carrying == [("core.bst", "pinned-to-one-job")]


def test_a_raw_span_has_no_wall_and_no_floor_against_one():
    """A `TaskSpan` carries no clamped start and finish: the join runs, and compares with no duration."""
    span = TaskSpan(
        task_key=TaskKey(element_uid="core.bst", task_kind=TaskKind.BUILD, phase="BUILD"),
        ts_us=0,
        dur_us=1,
        resources=[],
        primary_resource=None,
    )
    detail = {"element_uid": "core.bst", "duration_us": 10_000_000, "realizable_saving_us": 9_000_000}
    analysis = {"critical_path_detail": [detail], "total_duration_us": 10_000_000}
    report = json.loads((FIXTURE / "plane2.json").read_text(encoding="utf-8"))
    assert correlate(analysis, report, tasks=[span])["actionable"]
