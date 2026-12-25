"""UX-1579: across host classes the total is read against the median element ratio, not against 1.0."""

import json
import pathlib
import subprocess
import sys

import pytest

HOST_A = {"schema": "host/v2", "cpu_model": "Xeon A", "cpu_count": 16, "memory_bytes": 64 << 30}
HOST_B = {"schema": "host/v2", "cpu_model": "EPYC B", "cpu_count": 16, "memory_bytes": 64 << 30}
UIDS = [f"e{i}.bst" for i in range(6)]
BASE = dict.fromkeys(UIDS, 4000000)


def _run(tmp_path, name, durations, host):
    run_dir = tmp_path / name
    run_dir.mkdir()
    identity = {"manifest_hash": "fixture-project", "targets": [UIDS[0]]}
    spans, at = [], 0
    for uid, dur in durations.items():
        spans.append(
            {
                "task_key": f"{uid}|BUILD|BUILD|0",
                "ts_us": at,
                "dur_us": dur,
                "resources": ["PROCESS"],
                "primary_resource": "PROCESS",
            }
        )
        at += dur
    context = {
        "trace_epsilon_us": 1000,
        "resource_capacities": {"PROCESS": 2},
        "run_identity": identity,
        "wall_clock": {"start_us": 0, "end_us": at},
        "host_manifest": host,
    }
    (run_dir / "run-context.json").write_text(json.dumps(context))
    graph = {
        "elements": [{"uid": uid, "requested_target": uid == UIDS[0]} for uid in UIDS],
        "dependencies": [],
        "run_identity_hash": identity["manifest_hash"],
    }
    (run_dir / "graph.json").write_text(json.dumps(graph))
    trace = {"run_identity_hash": identity["manifest_hash"], "spans": spans, "phases": []}
    (run_dir / "trace.json").write_text(json.dumps(trace))
    return str(run_dir)


def _compare(tmp_path, candidate, candidate_host):
    baseline = _run(tmp_path, "base", BASE, HOST_A)
    cand = _run(tmp_path, "cand", candidate, candidate_host)
    out = subprocess.run(
        [sys.executable, "-m", "bga.cli", "compare", baseline, cand, "--format", "json"], capture_output=True, text=True
    )
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def _scaled(factor, **overrides):
    return {uid: overrides.get(uid, round(dur * factor)) for uid, dur in BASE.items()}


def test_uniform_drift_across_hosts_is_host_speed(tmp_path):
    doc = _compare(tmp_path, _scaled(0.88), HOST_B)
    assert doc["verdict_kind"] == "host_speed"
    assert doc["verdict"] == "no change beyond host speed"


def test_one_outlier_across_hosts_still_reads_improved(tmp_path):
    # e0 10% below the 0.88 drift: 352 ms of a 24 s baseline, over 1% (5% is 176 ms, inside it).
    doc = _compare(tmp_path, _scaled(0.88, **{UIDS[0]: round(4_000_000 * 0.88 * 0.90)}), HOST_B)
    assert doc["verdict_kind"] == "improved"


def test_same_host_uniform_drift_reads_improved_as_before(tmp_path):
    doc = _compare(tmp_path, _scaled(0.88), HOST_A)
    assert doc["verdict_kind"] == "improved"


def test_the_band_half_width_decides_where_the_fixed_rule_would_not():
    from bga.compare import _total_kind

    def _is_host_speed(base, total, ratio, band):
        return _total_kind(base, total, ratio, band) == "no_significant_change"

    band = {"low_us": 23_000_000, "high_us": 25_000_000}  # half-width 1 s; the fixed 1% of 24 s is 0.24 s
    predicted = 0.88 * 24_000_000
    assert _is_host_speed(24_000_000, predicted + 500_000, 0.88, band)
    assert not _is_host_speed(24_000_000, predicted + 1_500_000, 0.88, band)
    assert not _is_host_speed(24_000_000, predicted + 500_000, 0.88, None)


def test_the_gate_keeps_the_raw_direction():
    from bga.compare import regression_gate_failed

    class Comparison:
        verdict_kind = "host_speed"
        baseline_band = {"low_us": 98, "high_us": 102}
        baseline_metrics = {"total_duration_us": 100}
        candidate_metrics = {"total_duration_us": 105}

    assert regression_gate_failed(Comparison(), against_band=True)
    Comparison.candidate_metrics = {"total_duration_us": 95}
    assert not regression_gate_failed(Comparison(), against_band=True)


def test_raw_better_but_slower_than_the_host_predicts_reads_regressed(tmp_path):
    # Codex on #366: five at 3.52 s and one at 4 s - total 21.6 s against 24 s, but x0.88 predicts 21.12 s.
    doc = _compare(tmp_path, _scaled(0.88, **{UIDS[0]: 4_000_000}), HOST_B)
    assert doc["deltas"]["total_duration_us"] < 0 and doc["verdict_kind"] == "regressed", doc["verdict"]


def test_the_text_says_what_the_verdict_was_read_against(tmp_path):
    baseline = _run(tmp_path, "base", BASE, HOST_A)
    cand = _run(tmp_path, "cand", _scaled(0.88, **{UIDS[0]: 4_000_000}), HOST_B)
    out = subprocess.run([sys.executable, "-m", "bga.cli", "compare", baseline, cand], capture_output=True, text=True)
    assert (
        "Verdict: REGRESSED\n  the hosts differ; total x0.900, median element x0.880 - 0.48s slower than" in out.stdout
    )


def test_an_unchanged_total_slower_than_the_host_predicts_reads_regressed(tmp_path):
    # Four at x0.88 and two at x1.24: the total is 24 s again, the median x0.88 predicts 21.12 s.
    doc = _compare(tmp_path, _scaled(0.88, **{UIDS[0]: 4_960_000, UIDS[1]: 4_960_000}), HOST_B)
    assert doc["deltas"]["total_duration_us"] == 0 and doc["verdict_kind"] == "regressed", doc["verdict"]


def test_the_band_gate_keeps_the_raw_direction_under_a_host_adjusted_verdict():
    from bga.compare import regression_gate_failed

    class Comparison:
        verdict_kind = "regressed"
        host_comparison = {"status": "different"}
        baseline_band = {"n": 3, "low_us": 23_000_000, "high_us": 25_000_000, "median_us": 24_000_000}
        baseline_metrics = {"total_duration_us": 24_000_000}
        candidate_metrics = {"total_duration_us": 21_600_000}

    assert not regression_gate_failed(Comparison(), against_band=True)


def _why(tmp_path, candidate, candidate_host):
    doc = _compare(tmp_path, candidate, candidate_host)
    return doc, doc["verdict_provenance"]["rule"]["sentence"]


def test_a_host_adjusted_verdict_is_explained_against_the_median_prediction(tmp_path):
    # UX-1689, Codex on #384: the sets are equal, so "added or removed" is wrong; e0 is the only element above x0.880.
    doc, why = _why(tmp_path, _scaled(0.88, **{UIDS[0]: 4_000_000}), HOST_B)
    assert doc["verdict_kind"] == "regressed"
    assert "median element ratio x0.880" in why and "predicts 21.12s" in why
    assert "e0.bst (+0.48s)" in why and "e1.bst" not in why
    assert "added or removed" not in why and "No element present in both runs" not in why
    paths = [entry["path"] for entry in doc["verdict_provenance"]["evidence"]]
    assert "element_deltas.median_ratio" in paths
    assert "element_deltas.rows[element_uid=e0.bst].residual_us" in paths
    assert "element_deltas.counts.grew" not in paths


def test_the_culprits_are_ranked_by_seconds_beyond_the_prediction(tmp_path):
    # Over the 3.52 s prediction: e1 +0.60 s, e0 +0.12 s, e2 +0.04 s - the order is seconds, not input order.
    candidate = _scaled(0.88, **{UIDS[0]: 3_640_000, UIDS[1]: 4_120_000, UIDS[2]: 3_560_000})
    doc, why = _why(tmp_path, candidate, HOST_B)
    assert doc["verdict_kind"] == "regressed", doc["verdict"]
    assert why.index("e1.bst") < why.index("e0.bst") < why.index("e2.bst")


def test_an_improved_host_adjusted_verdict_names_the_elements_faster_than_the_prediction(tmp_path):
    doc, why = _why(tmp_path, _scaled(0.88, **{UIDS[0]: round(4_000_000 * 0.88 * 0.90)}), HOST_B)
    assert doc["verdict_kind"] == "improved"
    assert "faster than that ratio predicts" in why and "e0.bst (-0.35s)" in why
    assert "added or removed" not in why


def test_the_same_host_explanation_is_unchanged(tmp_path):
    doc, why = _why(tmp_path, _scaled(0.88), HOST_A)
    assert doc["verdict_kind"] == "improved"
    assert "median" not in why and "6 elements present in both runs shrank" in why


# UX-1754: the guide beside what `bga compare` prints and exits with on the pairs it names.
GUIDES = pathlib.Path(__file__).resolve().parents[2] / "docs/guides"
CLI = (GUIDES / "cli.md").read_text(encoding="utf-8")
SECTION = CLI.partition("#### The verdict can differ from the total's sign\n")[2].partition("\n`--band-k K`")[0]
WORDS = " ".join(SECTION.split())
SAME_TOTAL = _scaled(0.88, **dict.fromkeys(UIDS[:2], round(BASE[UIDS[0]] * 1.24)))
SLOWER_HOST = _scaled(1.15)


def _gated(tmp_path, candidate, *flags):
    runs = _run(tmp_path, "base", BASE, HOST_A), _run(tmp_path, "cand", candidate, HOST_B)
    command = [sys.executable, "-m", "bga.cli", "compare", *runs, "--fail-on-regression", "--allow-cross-host", *flags]
    return subprocess.run(command, capture_output=True, text=True)


def test_the_example_is_what_compare_prints(tmp_path):
    example = SECTION.partition("```text\n")[2].partition("```")[0]
    assert example.startswith("Verdict: REGRESSED\n") and example in _gated(tmp_path, SAME_TOTAL).stdout
    assert "four elements of six ran in 0.88 of their time and two took 1.24" in WORDS


@pytest.mark.parametrize(
    "candidate, flags, code, verdict",
    [
        (SAME_TOTAL, (), 0, "REGRESSED"),
        (SLOWER_HOST, (), 4, "NO CHANGE BEYOND HOST SPEED"),
        (SAME_TOTAL, ("--discount-shift=proven",), 4, "REGRESSED"),
        (SLOWER_HOST, ("--discount-shift=proven",), 0, "NO CHANGE BEYOND HOST SPEED"),
    ],
)
def test_the_gate_leaves_the_median_in_unless_the_switch_is_passed(tmp_path, candidate, flags, code, verdict):
    out = _gated(tmp_path, candidate, *flags)
    assert (out.returncode, f"Verdict: {verdict}\n" in out.stdout) == (code, True), out.stderr
    for said in (
        "does not take the median out unless `--discount-shift` is passed",
        "With `--allow-cross-host` alone, the pair above passes the gate, and a build that is only 15% slower throughout "
        "fails it under `no change beyond host speed`",
        "With `--discount-shift=proven` beside it the gate follows the verdict in both",
    ):
        assert said in WORDS


@pytest.mark.parametrize("kept, basis", [(4, "other-host"), (5, "same-key")])
def test_the_median_stands_in_below_five_elements_with_their_key(kept, basis):
    from bga import shift

    rows = [
        {"uid": uid, "presence": "both", "baseline_us": us, "candidate_us": 2 * us, "same_key": i < kept}
        for i, (uid, us) in enumerate(BASE.items())
    ]
    assert shift.decide(None, rows, hosts_differ=True, settings=None, k=3)["basis"] == basis
    assert "is the median element's (`UX-1579`), unless five or more elements kept their cache key" in WORDS


@pytest.mark.parametrize("guide", ["ci-comment.md", "json-contracts.md"])
def test_the_other_guides_lead_here(guide):
    assert "cli.md#the-verdict-can-differ-from-the-totals-sign" in (GUIDES / guide).read_text(encoding="utf-8")
