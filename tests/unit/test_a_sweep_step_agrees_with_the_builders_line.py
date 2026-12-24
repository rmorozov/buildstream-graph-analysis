"""UX-3419: `sweep` proposes no more builders than the report's `Builders:` line says for the run."""

import json
import re

import pytest

from bga import cli
from tests.fixtures.topologies import _build, _element, _span, write_run_dir

S = 1_000_000
UIDS = [f"e{i}.bst" for i in range(5)]  # five independent builds on four builders: the knee is 5


def _store(tmp_path, cpu_s=None, host=4, memory_mb=None):
    """A store run of `UIDS`; with `cpu_s`, a Plane 2 report of that many CPU seconds per element beside it.
    With `memory_mb`, that much host RAM and elements peaking at 1 GiB each."""
    spans = [_span(uid, (i // 4) * 10 * S, 10 * S) for i, uid in enumerate(UIDS)]
    elements = [dict(_element(uid, requested_target=True), element_kind="autotools") for uid in UIDS]
    context, graph, trace = _build(elements, [], spans, wall_end_us=20 * S, max_jobs=4)
    context = {**context, "host_cpu_count": host, "resource_capacities": {"PROCESS": 4}}
    context["run_identity"] = {"targets": ["all.bst"]}
    context["native_max_jobs"] = host  # the chain alone fills the host: the jobserver-off line
    if memory_mb:
        context["host_memory_mb"] = memory_mb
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
        if memory_mb:
            native["peak_memory"] = {"per_element": {uid: {"peak_rss_kb": 1024 * 1024} for uid in UIDS}}
        (snapshot / "plane2.json").write_text(json.dumps(native), encoding="utf-8")
    return run


def _sweep(capsys, run, *extra):
    assert cli.main(["sweep", str(run), *extra]) == 0
    return capsys.readouterr().out


def _line(capsys, run, *extra):
    """The count the report's `Builders:` line prints for this run."""
    assert cli.main(["analyze", str(run), *extra]) == 0
    found = re.search(r"(?m)^Builders: (\d+|none)", capsys.readouterr().out)
    return 0 if found[1] == "none" else int(found[1])


def _under_the_knee(text):
    lines = text.splitlines()
    knee = next(i for i, line in enumerate(lines) if line.startswith("Knee point (PROCESS): capacity 5"))
    return lines[knee + 1]


def test_a_knee_past_the_cores_is_not_proposed_and_the_line_says_why(tmp_path, capsys):
    text = _sweep(capsys, _store(tmp_path, cpu_s=14))  # 3.5 cores busy at 4 builders: 4 cores feed 4
    lines = text.splitlines()
    knee = next(i for i, line in enumerate(lines) if line.startswith("Knee point (PROCESS): capacity 5"))
    assert lines[knee + 1].startswith("  No build at 5 builders is proposed. Keep 4 builders: ")
    assert "so the host's 4 cores feed 4" in lines[knee + 1]
    assert "--builders 5" not in text and "Next:" not in text


@pytest.mark.parametrize("cpu_s", [None, 4], ids=["no-plane2", "cores-to-spare"])
def test_a_knee_the_report_allows_is_still_proposed(tmp_path, capsys, cpu_s):
    run = _store(tmp_path, cpu_s=cpu_s, host=8)
    assert _line(capsys, run) == 5
    text = _sweep(capsys, run)
    assert "bga snapshot --fresh-cache -- bst --builders 5 build all.bst" in text
    assert "No build at" not in text


@pytest.mark.parametrize("cpu_s", [None, 4], ids=["no-plane2", "host-core-cap"])
def test_no_knee_past_the_line_is_proposed(tmp_path, capsys, cpu_s):
    run = _store(tmp_path, cpu_s=cpu_s)
    assert _line(capsys, run) == 4
    text = _sweep(capsys, run)
    said = _under_the_knee(text)
    assert said.startswith("  No build at 5 builders is proposed. ")
    assert ("The report's line: Builders: 4 with" if cpu_s is None else "the host's 4 cores cap it") in said
    assert "--builders 5" not in text


def test_a_line_that_proposes_none_leaves_no_build(tmp_path, capsys):
    run = _store(tmp_path, cpu_s=4, host=8, memory_mb=512)  # one element alone peaks past the host
    assert _line(capsys, run) == 0
    text = _sweep(capsys, run)
    assert _under_the_knee(text).startswith("  No build at 5 builders is proposed. Builders: none proposed - ")
    assert "Next:" not in text


def test_a_plane2_report_given_to_sweep_is_the_one_its_line_reads(tmp_path, capsys):
    run = _store(tmp_path, host=8)
    other = _store(tmp_path / "other", cpu_s=28, host=8)  # 7 of 8 cores busy: 4 builders feed them
    given = ["--plane2", str(other.parent / "plane2.json")]
    assert (_line(capsys, run), _line(capsys, run, *given)) == (5, 4)
    assert "No build at" not in _sweep(capsys, run)
    assert _under_the_knee(_sweep(capsys, run, *given)).startswith("  No build at 5 builders is proposed. ")


def test_a_malformed_sibling_report_is_warned_about_once(tmp_path, capsys):
    run = _store(tmp_path, cpu_s=14)
    (run.parent / "plane2.json").write_text('{"per_element_parallelism": {"a": 1}}', encoding="utf-8")
    assert cli.main(["sweep", str(run)]) == 0
    seen = capsys.readouterr()
    assert seen.err.count("Warning: the report's Builders line") == 1
    assert _under_the_knee(seen.out).startswith("  No build at 5 builders is proposed. The report's line:")
