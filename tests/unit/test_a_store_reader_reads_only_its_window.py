"""UX-4005: the page, an analysis and a comparison read the last runs of a store, not each one.

The whole listing is the reference: a windowed one is its tail, and a verdict is that of the plain rule over the last runs.
"""

import json
import os
import random

import pytest

from bga import buildclass, compare, counted, run_store, store_aggregate
from tests.unit.test_a_past_build_counts_by_one_rule import ALL_CACHED, _build
from tools import bga_snapshot, bga_view
from tools.bga_snapshot import store_listing

HITS = {"full": (5, 0), "incremental": (2, 3), "cached": (0, 5)}


def _run(
    project, index, seconds, build_type="review", host="a", kind="incremental", elements=(), findings=None, **outcome
):
    processed, skipped = HITS[kind]
    begin = 1_780_000_000_000_000 + index * 10**9
    snapshot = os.path.join(
        run_store.runs_dir(str(project)), f"20260601T{index // 3600:02d}{index // 60 % 60:02d}{index % 60:02d}Z"
    )
    os.makedirs(os.path.join(snapshot, "run"))
    context = {
        "build_outcome": outcome,
        "build_class": {"type": build_type, "variant": {}},
        "host_manifest": {"cpu_model": host, "cpu_count": 8},
        "wall_clock": {"start_us": begin, "end_us": begin + int(seconds * 10**6)},
        "queue_summary": {"build": {"processed": processed, "skipped": skipped, "failed": 0}},
    }
    rows = [{"element_uid": uid, "duration_us": index + 1} for uid in elements]
    documents = {"run/run-context.json": context, "element-slice.json": {"elements": rows}}
    if findings is not None:
        fingerprint = {"producer": compare.producer.stamp()}
        documents["analyze.json"] = {"fingerprint": fingerprint, "findings": [{"id": name} for name in findings]}
    for name, document in documents.items():
        with open(os.path.join(snapshot, name), "w") as handle:
            json.dump(document, handle)
    return os.path.join(snapshot, "run")


@pytest.fixture
def project(tmp_path):
    (tmp_path / "project.conf").write_text("name: p\n")
    return tmp_path


@pytest.fixture
def read(monkeypatch):
    """The snapshots whose record of the build was read."""
    seen, real = [], bga_snapshot._run_measurements
    monkeypatch.setattr(bga_snapshot, "_run_measurements", lambda path: seen.append(path) or real(path))
    return seen


def _any_store(project, seed, count):
    rng = random.Random(seed)
    for index in range(count):
        failed = {"failed_elements": ["a.bst"]} if rng.random() < 0.15 else {}
        sort = rng.choice(["review", "review", "night"]), rng.choice("aab"), rng.choice(list(HITS))
        _run(project, index, rng.choice([90, 99, 100, 101, 140]), *sort, **failed)


def _plain(rows, window):
    """The rule spelled out: each run beside the last `window` before it of its class, host and kind."""
    verdicts, measured = [], []
    for row in rows:
        if row["incomplete_reason"]:
            verdicts.append(None)
            continue
        kind, cached = bga_snapshot._kind_and_cached(row["cache_hit_rate"])
        group = row["host_class"], buildclass.key(row.get("build_class"))
        before = [
            us
            for us, was, g, empty in measured
            if g == group and counted.kinds_match(kind, was) and (cached or not empty)
        ]
        band = compare.compute_band(before[-window:])
        widened = band and compare.widen_band(band, band["median_us"])
        verdicts.append(widened and compare.classify_against_band(row["total_duration_us"], widened))
        measured.append((row["total_duration_us"], kind, group, cached))
    return verdicts


@pytest.mark.parametrize("seed", range(6))
def test_a_window_is_the_tail_of_the_whole_listing(project, monkeypatch, seed):
    monkeypatch.setattr(compare, "STORE_BAND_WINDOW", 5)
    _any_store(project, seed, 90)

    whole, shown = store_listing(str(project)), store_listing(str(project), 12)

    assert shown["snapshots"] == whole["snapshots"][-12:]
    assert (shown["count"], shown["shown"], shown["total_bytes"]) == (90, 12, whole["total_bytes"])
    verdicts = [row["verdict_kind"] for row in whole["snapshots"]]
    assert verdicts == _plain(whole["snapshots"], 5)
    assert {"regressed", None} < set(verdicts)


def test_the_page_reads_its_rows_and_the_runs_that_judge_them(project, monkeypatch, read):
    monkeypatch.setattr(compare, "STORE_BAND_WINDOW", 20)
    runs = [_run(project, index, 100) for index in range(200)]

    bga_view.store_payload(runs[-1])

    assert len(read) == 12 + 20
    assert len(bga_view.history(runs[-1])) == 20


def test_a_rare_class_is_looked_for_until_its_rows_are_judged(project, monkeypatch, read):
    monkeypatch.setattr(compare, "STORE_BAND_WINDOW", 3)
    for index in range(60):
        _run(project, index, 200 if index % 10 == 9 else 100, "night" if index % 10 == 9 else "review")
    [*_, night] = store_listing(str(project), 12)["snapshots"]
    assert night["verdict_kind"] == "no_significant_change"
    assert len(read) == 41, "the last night needs three more: the 50th, 40th and 30th; the other night one before that"


@pytest.mark.parametrize("other", [{}, {"build_type": "night"}, {"failed_elements": ["a.bst"]}])
def test_an_age_is_exact_only_where_no_run_before_it_may_have_it(project, other):
    """A band of the last few runs does not show when a finding began."""
    older = _run(project, 0, 100, findings=["slow"], **other)
    runs = [_run(project, index, 100, findings=["slow"]) for index in range(1, 6)]
    side = compare._from_document({"findings": [{"id": "slow", "title": "t"}]})

    def ages(given, baseline=runs[-1]):
        [row] = compare.findings_diff(side, side, baseline, given)["persisting"]
        return row["age"], row["age_exact"]

    assert ages(runs[1:-1]) == (5, False)
    assert ages(runs[:-1]) == (6, bool(other))
    assert ages(runs[2:], baseline=runs[1]) == (2, False), "a baseline older than each run given"
    assert ages(runs[2:], baseline=older) == (2, True), "and the first of the store"
    if not other:
        assert ages([older, *runs[:-1]]) == (7, True)


def test_an_elements_history_goes_as_far_as_the_page():
    assert store_aggregate.HISTORY_WALK_MAX == compare.STORE_BAND_WINDOW


def test_an_age_is_exact_for_the_candidate_not_for_its_baseline(project):
    """A baseline that built something takes no run that built nothing; a candidate that built nothing does."""
    home = project / ".bga" / "runs"
    first = _build(home, 1, 100, **ALL_CACHED)
    runs = [_build(home, day, 100) for day in range(2, 6)]
    candidate = _build(home, 6, 100, **ALL_CACHED)
    named = [row["id"] for row in compare.compare_runs(runs[-1], candidate).findings_diff["persisting"]]
    for run in (first, *runs):
        document = {"fingerprint": {"producer": compare.producer.stamp()}, "findings": [{"id": uid} for uid in named]}
        (run.parent / "analyze.json").write_text(json.dumps(document))

    def ages(given):
        rows = compare.compare_runs(runs[-1], candidate, baseline_runs=given).findings_diff["persisting"]
        return {(row["age"], row["age_exact"]) for row in rows}

    assert named and ages(runs[:-1]) == {(5, False)}
    assert ages([first, *runs[:-1]]) == {(6, True)}
