"""UX-3419: `sweep` proposes no more builders than the run's own builder recommendation."""

import json

import pytest

from bga import cli, next_steps
from tests.fixtures.topologies import _build, _element, _span, write_run_dir

S = 1_000_000
UIDS = [f"e{i}.bst" for i in range(5)]  # five independent builds on four builders: the knee is 5


def _store(tmp_path, cpu_s=None, host=4):
    """A store run of `UIDS`; with `cpu_s`, a Plane 2 report of that many CPU seconds per element beside it."""
    spans = [_span(uid, (i // 4) * 10 * S, 10 * S) for i, uid in enumerate(UIDS)]
    elements = [dict(_element(uid, requested_target=True), element_kind="autotools") for uid in UIDS]
    context, graph, trace = _build(elements, [], spans, wall_end_us=20 * S, max_jobs=4)
    context = {**context, "host_cpu_count": host, "resource_capacities": {"PROCESS": 4}}
    context["run_identity"] = {"targets": ["all.bst"]}
    project = tmp_path / "project"
    snapshot = project / ".bga" / "runs" / "20260101T000000Z"
    run = write_run_dir(snapshot, (context, graph, trace))
    (project / "project.conf").write_text("name: sweep\nmin-version: 2.0\n", encoding="utf-8")
    if cpu_s:
        native = {
            "by_element": dict.fromkeys(UIDS, 1),
            "wall_span_s": 20,
            "cpu_time": {
                "total_cpu_us": len(UIDS) * cpu_s * S,
                "per_element": {uid: {"cpu_us": cpu_s * S} for uid in UIDS},
            },
        }
        (snapshot / "plane2.json").write_text(json.dumps(native), encoding="utf-8")
    return run


def _sweep(capsys, run):
    assert cli.main(["sweep", str(run)]) == 0
    return capsys.readouterr().out


def test_a_knee_past_the_cores_is_not_proposed_and_the_line_says_why(tmp_path, capsys):
    text = _sweep(capsys, _store(tmp_path, cpu_s=14))  # 3.5 cores busy at 4 builders: 4 cores feed 4
    lines = text.splitlines()
    knee = next(i for i, line in enumerate(lines) if line.startswith("Knee point (PROCESS): capacity 5"))
    assert lines[knee + 1].startswith("  No build at 5 builders is proposed. Keep 4 builders: ")
    assert "so the host's 4 cores feed 4" in lines[knee + 1]
    assert "--builders 5" not in text and "Next:" not in text


@pytest.mark.parametrize("cpu_s", [None, 4], ids=["no-plane2", "cores-to-spare"])
def test_a_knee_the_report_allows_is_still_proposed(tmp_path, capsys, cpu_s):
    text = _sweep(capsys, _store(tmp_path, cpu_s=cpu_s))
    assert "bga snapshot --fresh-cache -- bst --builders 5 build all.bst" in text
    assert "No build at" not in text


def test_a_host_core_cap_is_measured_past(tmp_path):
    """The report's own step there is `bga sweep` above the cap."""
    capped = {"recommended_builders": 4, "binding_constraint": "host_cores", "verdict": "-"}
    assert not next_steps.builders_kept(5, capped)
    assert next_steps.builders_kept(5, {**capped, "binding_constraint": "CPU"})
