"""UX-2851: a run with everything cached is skipped as a baseline, says that it built nothing, and blames no hook."""

import json
import subprocess
import sys

import pytest

from bga import plane2, run_store
from tools.bga_snapshot import _baseline_for, _healthy_baseline, _walkback_notice

UIDS = ("a.bst", "b.bst", "big.bst", "z.bst")


def _snapshot(runs, name, built, failed=(), processes=0):
    """A stored run whose trace holds a BUILD span for each `{uid: seconds}` of `built`, and a pull for the rest."""
    run = runs / name / "run"
    run.mkdir(parents=True)
    spans, at = [], 0
    for uid in UIDS:
        kind, seconds = ("BUILD", built[uid]) if uid in built else ("PULL", 0)
        resource = "PROCESS" if kind == "BUILD" else "DOWNLOAD"
        spans.append(
            {
                "task_key": f"{uid}|{kind}|{kind}|0",
                "ts_us": at,
                "dur_us": int(seconds * 1e6),
                "resources": [resource],
                "primary_resource": resource,
            }
        )
        at += int(seconds * 1e6)
    identity = {"manifest_hash": "project", "targets": ["z.bst"]}
    files = {
        "trace.json": {"run_identity_hash": "project", "spans": spans if built else [], "phases": []},
        "graph.json": {
            "elements": [{"uid": uid, "requested_target": uid == "z.bst"} for uid in UIDS],
            "dependencies": [],
            "run_identity_hash": "project",
        },
        "run-context.json": {
            "trace_epsilon_us": 1000,
            "resource_capacities": {"PROCESS": 2},
            "run_identity": identity,
            "wall_clock": {"start_us": 0, "end_us": at + 2_000_000},
            "build_outcome": {"failed_elements": list(failed), "failed_count": len(failed)},
        },
    }
    for each, document in files.items():
        (run / each).write_text(json.dumps(document))
    (runs / name / "plane2.json").write_text(json.dumps({"schema": "plane2/v4", "process_count": processes}))
    (runs / name / "plane2.log.gz").write_bytes(b"")
    return str(runs / name)


@pytest.fixture
def runs(tmp_path):
    (tmp_path / "project.conf").write_text("name: x\n")
    return tmp_path / ".bga" / "runs"


def test_the_third_build_compares_with_the_first(runs):
    first = _snapshot(runs, "20261223T000001Z", {"a.bst": 5, "big.bst": 60, "z.bst": 1})
    cached = _snapshot(runs, "20261223T000002Z", {})
    baseline, skipped = _healthy_baseline([first, cached])
    assert (baseline, skipped) == (first, [cached])
    notice = _walkback_notice(baseline, skipped)
    assert "20261223T000002Z built nothing, everything was cached" in notice and "did not finish" not in notice


def test_a_run_that_built_nothing_is_compared_with_the_run_before_it(runs):
    """Two warm runs compare; a warm one against the last real build is refused as another kind of run."""
    first = _snapshot(runs, "20261223T000001Z", {"a.bst": 5})
    warm, again, changed = (
        _snapshot(runs, f"20261223T00000{i}Z", built) for i, built in ((2, {}), (3, {}), (4, {"a.bst": 5}))
    )
    assert _baseline_for(warm, [first]) == (first, [])
    assert _baseline_for(again, [first, warm]) == (warm, [])
    assert _baseline_for(changed, [first, warm, again]) == (first, [warm, again])


def test_a_failed_first_element_is_named_as_unfinished(runs):
    """The queue died before its first BUILD span: that is a failure, and a run with one build is a baseline."""
    one = _snapshot(runs, "20261223T000001Z", {"z.bst": 1})
    dead = _snapshot(runs, "20261223T000002Z", {"a.bst": 1}, failed=["a.bst"])
    cached = _snapshot(runs, "20261223T000003Z", {})
    baseline, skipped = _healthy_baseline([one, dead, cached])
    assert (baseline, skipped) == (one, [dead, cached])
    notice = _walkback_notice(baseline, skipped)
    assert "20261223T000002Z records a build that did not finish" in notice
    assert "20261223T000003Z built nothing" in notice


def test_the_cached_runs_report_blames_no_hook(runs):
    cached = _snapshot(runs, "20261223T000001Z", {})
    built = _snapshot(runs, "20261223T000002Z", {"z.bst": 1})
    said = plane2.absence(f"{cached}/run")
    assert said == plane2.NOTHING_BUILT and "hook" not in said
    assert "failed to attach" in plane2.absence(f"{built}/run")


def test_prune_keeps_the_run_the_next_build_compares_with(runs):
    from tools.bga_snapshot import _protected

    first = _snapshot(runs, "20261223T000001Z", {"z.bst": 1})
    for name in ("20261223T000002Z", "20261223T000003Z"):
        _snapshot(runs, name, {})
    assert first in _protected(str(runs.parent.parent))


def test_a_trace_that_cannot_be_read_is_no_claim(tmp_path):
    assert run_store.built_nothing(str(tmp_path)) is False


def test_the_headline_says_everything_was_cached():
    from types import SimpleNamespace

    from bga.findings import diagnose

    def said(built):
        cache = {"built_elements": built, "cached_elements": 3}
        return diagnose(SimpleNamespace(floors={}, total_duration_us=2_000_000, signals={"cache": cache}))["sentence"]

    assert said(0).startswith("Everything was cached")
    assert said(1).startswith("Neither the chain nor the scheduler")


def test_the_changed_list_leads_with_the_longest(runs):
    before = _snapshot(runs, "20261223T000001Z", {})
    after = _snapshot(runs, "20261223T000002Z", {"a.bst": 1, "b.bst": 0.5, "big.bst": 60, "z.bst": 9})
    out = subprocess.run(
        [sys.executable, "-m", "bga.cli", "compare", f"{before}/run", f"{after}/run", "--allow-mismatch"],
        capture_output=True,
        text=True,
    )
    listed = [line.split(":")[0].strip() for line in out.stdout.splitlines() if ": not built in the baseline (" in line]
    assert listed == ["big.bst", "z.bst", "b.bst"], out.stdout + out.stderr
