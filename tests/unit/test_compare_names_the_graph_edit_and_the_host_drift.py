"""UX-1400: `compare` names the declared-graph edit, ranks elements past the host's drift, and keys the host on GiB.

Field pair 953683fb vs 783dba2b: openssl -> cmake-stage1 removed, median x1.0846, and a 6 MB RAM gap read as cross-host.
"""

import json
from types import SimpleNamespace

import pytest

from bga import hostinfo
from bga.compare import _compare_results, compare_runs
from bga.ingest.models import DependencyEdge, Element
from bga.report.text import format_compare_text

GIB = 1024**3
HOST = {"schema": "host/v2", "cpu_model": "EPYC 7B13", "cpu_count": 4, "memory_bytes": 16765681664}


def _side(durations: dict, manifest=None):
    return SimpleNamespace(
        run_id="r",
        total_duration_us=sum(durations.values()),
        floors={},
        confidence={"primary": 1.0, "run_mode": "incremental"},
        attribution={},
        violations=[],
        signals={"element_durations": dict(durations)},
        run_instance={"host_manifest": manifest} if manifest else {},
        built_elements=set(durations),
    )


def _compare(base: dict, cand: dict, base_edges=(), cand_edges=(), base_host=HOST, cand_host=HOST):
    elements = [Element(uid=uid) for uid in sorted(set(base) | set(cand))]
    return _compare_results(
        _side(base, base_host),
        _side(cand, cand_host),
        elements,
        elements,
        candidate_dependencies=None if cand_edges is None else list(cand_edges),
        baseline_dependencies=None if base_edges is None else list(base_edges),
    )


class TestTheDeclaredGraphEdit:
    EDGES = [DependencyEdge("openssl", "cmake"), DependencyEdge("zlib", "cmake"), DependencyEdge("a", "b", "build")]

    def test_a_removed_edge_is_named(self):
        durations = {"openssl": 10, "cmake": 10, "zlib": 10, "a": 10, "b": 10}
        candidate = [*self.EDGES[1:2], DependencyEdge("a", "b", "runtime"), DependencyEdge("zlib", "openssl")]
        comparison = _compare(durations, durations, self.EDGES, candidate)
        diff = comparison.edge_diff
        assert [(e["predecessor"], e["successor"]) for e in diff["removed"]] == [("openssl", "cmake")]
        assert [(e["predecessor"], e["successor"]) for e in diff["added"]] == [("zlib", "openssl")]
        assert diff["retyped"] == [
            {"predecessor": "a", "successor": "b", "baseline_type": "build", "candidate_type": "runtime"}
        ]
        assert "removed openssl -> cmake (build)" in format_compare_text(comparison)

    def test_the_same_graph_says_unchanged(self):
        durations = {"openssl": 10, "cmake": 10}
        comparison = _compare(durations, durations, self.EDGES, list(self.EDGES))
        assert comparison.edge_diff["removed"] == comparison.edge_diff["added"] == []
        assert "Declared graph: unchanged (3 -> 3 edges)" in format_compare_text(comparison)

    def test_a_side_with_no_edges_is_no_graph_not_every_edge_added(self):
        comparison = _compare({"a": 10}, {"a": 10}, [], self.EDGES)
        assert comparison.edge_diff is None
        assert "Declared graph: not compared - the baseline carries no declared edges" in format_compare_text(
            comparison
        )

    def test_a_missing_graph_is_no_diff(self):
        comparison = _compare({"a": 10}, {"a": 10}, None, self.EDGES)
        assert comparison.edge_diff is None
        assert "the baseline carries no declared edges" in format_compare_text(comparison)
        assert "Declared graph" not in format_compare_text(_compare({"a": 10}, {"a": 10}, None, None))

    def test_a_null_dependency_type_reads_unknown(self):
        base = [DependencyEdge("a", "b", None), DependencyEdge("c", "d", None)]
        diff = _compare({"a": 10}, {"a": 10}, base, [DependencyEdge("a", "b", "build"), base[1]]).edge_diff
        assert diff["retyped"] == [
            {"predecessor": "a", "successor": "b", "baseline_type": "unknown", "candidate_type": "build"}
        ]


class TestTheResidualAfterTheHostsDrift:
    def _pair(self):
        base = {f"gcc-{i}": 1_000_000_000 for i in range(9)}
        base["big"], base["outlier"] = 10_000_000_000, 500_000_000
        cand = {uid: round(us * 1.08) for uid, us in base.items()}
        cand["outlier"] = round(base["outlier"] * 1.9)
        return base, cand

    def test_the_median_ratio_is_the_uniform_drift(self):
        deltas = _compare(*self._pair()).element_deltas
        assert deltas["median_ratio"] == pytest.approx(1.08)
        assert deltas["median_ratio_n"] == 11

    def test_zero_sub_second_and_one_sided_rows_stay_out_of_the_median(self):
        base, cand = self._pair()
        base["zero"], cand["zero"] = 0, 5_000_000
        for i in range(12):
            base[f"tiny-{i}"], cand[f"tiny-{i}"] = 1, 1000
        base["gone"], cand["new"] = 2_000_000_000, 3_000_000_000
        deltas = _compare(base, cand).element_deltas
        assert deltas["median_ratio"] == pytest.approx(1.08)
        assert deltas["median_ratio_n"] == 11

    def test_under_five_elements_ranks_by_raw_change_and_says_why(self):
        base = {"a": 4_000_000_000, "b": 2_000_000_000, "c": 1_000_000_000, "d": 1_000_000_000}
        cand = {"a": 4_400_000_000, "b": 2_200_000_000, "c": 1_900_000_000, "d": 1_050_000_000}
        comparison = _compare(base, cand)
        deltas = comparison.element_deltas
        assert (deltas["median_ratio"], deltas["median_ratio_n"]) == (None, 4)
        assert all(row["residual_us"] is None for row in deltas["rows"])
        text = format_compare_text(comparison)
        assert "Median per-element ratio" not in text
        assert "Ranked by raw change: 4 elements of 1 s or more in both runs, under the 5 a median ratio needs" in text
        assert text.index("  c: ") < text.index("  a: ")

    def test_the_outlier_ranks_above_a_larger_raw_delta(self):
        comparison = _compare(*self._pair())
        rows = {row["element_uid"]: row for row in comparison.element_deltas["rows"]}
        assert rows["big"]["delta_us"] > rows["outlier"]["delta_us"]
        assert rows["outlier"]["residual_us"] == pytest.approx(410_000_000, abs=1)
        assert abs(rows["big"]["residual_us"]) <= 1
        text = format_compare_text(comparison)
        assert "Median per-element ratio x1.080 over 11 elements" in text
        assert text.index("  outlier: ") < text.index("  big: ")


class TestTheHostKey:
    def test_six_megabytes_apart_is_the_same_host(self):
        other = dict(HOST, memory_bytes=16759390208)
        assert hostinfo.classify(HOST, other)["status"] == "same"
        comparison = _compare({"a": 10}, {"a": 11}, cand_host=other)
        assert comparison.host_comparison["status"] == "same"
        assert isinstance(comparison.comparability_warning, str)  # the producer-stamp note, never None here
        assert "Cross-host" not in comparison.comparability_warning

    def test_sixteen_against_sixty_four_gib_is_different(self):
        big = dict(HOST, memory_bytes=64 * GIB)
        answer = hostinfo.classify(dict(HOST, memory_bytes=16 * GIB), big)
        assert answer == {"status": "different", "differing": ["memory_bytes"], "missing": []}
        assert "memory: 16 GiB vs 64 GiB" in hostinfo.describe(answer, dict(HOST, memory_bytes=16 * GIB), big)

    def test_a_megabyte_under_sixteen_gib_is_sixteen_gib(self):
        assert (
            hostinfo.classify(dict(HOST, memory_bytes=16 * GIB - 2**20), dict(HOST, memory_bytes=16 * GIB))["status"]
            == "same"
        )
        assert hostinfo.memory_key(HOST["memory_bytes"]) == 16

    def test_unknown_memory_reads_unknown_not_none_gib(self):
        unread = dict(HOST, memory_bytes=None)
        text = hostinfo.describe(hostinfo.classify(unread, HOST), unread, HOST)
        assert "memory: unknown vs 16 GiB" in text

    def test_a_cpu_count_change_is_different(self):
        assert hostinfo.classify(HOST, dict(HOST, cpu_count=8))["differing"] == ["cpu_count"]

    def test_physical_cores_are_recorded_not_keyed(self):
        assert "physical_cores" not in hostinfo.COMPARED_FIELDS
        assert hostinfo.classify(dict(HOST, physical_cores=2), HOST)["status"] == "same"


def _write_run(root, name, edges, host):
    run = root / name
    run.mkdir()
    uids = ["a.bst", "b.bst", "c.bst"]
    (run / "graph.json").write_text(
        json.dumps(
            {
                "elements": [{"uid": u, "cache_key": None, "requested_target": u == "c.bst"} for u in uids],
                "dependencies": [{"predecessor": p, "successor": s, "dependency_type": "build"} for p, s in edges],
            }
        )
    )
    spans = [{"task_key": f"{u}|BUILD|BUILD|0", "ts_us": i * 10**6, "dur_us": 10**6} for i, u in enumerate(uids)]
    (run / "trace.json").write_text(json.dumps({"spans": spans}))
    context = {"trace_epsilon_us": 1000, "wall_clock": {"start_us": 0, "end_us": 3 * 10**6}, "max_jobs": 1}
    (run / "run-context.json").write_text(json.dumps(dict(context, host_manifest=host)))
    return run


def test_compare_runs_hands_the_run_dirs_edges_and_hosts_to_the_diff(tmp_path):
    edges = [("a.bst", "b.bst"), ("b.bst", "c.bst")]
    base = _write_run(tmp_path, "base", edges, HOST)
    cand = _write_run(tmp_path, "cand", edges[1:], dict(HOST, memory_bytes=16759390208))
    comparison = compare_runs(base, cand)
    removed = comparison.edge_diff["removed"]
    assert [(e["predecessor"], e["successor"]) for e in removed] == [("a.bst", "b.bst")]
    assert comparison.host_comparison["status"] == "same"
    assert isinstance(comparison.comparability_warning, str)
    assert "Cross-host" not in comparison.comparability_warning
