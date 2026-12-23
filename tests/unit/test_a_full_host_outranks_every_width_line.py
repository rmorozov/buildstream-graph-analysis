"""UX-2570, UX-2841: over every mix of wait, samples, width, pin and binding slot, `analyze` and `correlate` agree."""

import heapq
import itertools
import json
from types import SimpleNamespace

import pytest

from bga import correlate
from bga.findings import _plane2_findings, compute_findings
from bga.report.json import format_json
from tests.fixtures import topologies

US = 1_000_000
RAN = {"runq_cpu_us": 54 * US, "runq_measured": 194, "runq_unmeasured": 0}
WAIT = {"waited": {**RAN, "runq_us": 190 * US}, "did not wait": {**RAN, "runq_us": US}, "wait not measured": {}}
SAMPLES = {
    "no samples": {},
    "samples say nothing": {"starved_unknown": "too little free-core time"},
    "samples under the line": {"starved_wall_s": 0.0, "element_span_s": 60.0},
    "samples over the line": {"starved_wall_s": 50.0, "starved_lost_s": 30.0, "element_span_s": 60.0},
}
CASES = list(itertools.product(WAIT, SAMPLES, (0.55, 2.0), (2, 8), (False, True)))
#: What each line about the element itself says; none may stand beside a full host.
OWN_FAULT = (
    "waiting, not computing",
    "asked for -j1",
    "not achieving the parallelism",
    "granted cores busy",
    "already compute-bound",
    "would not shorten it much",
)


def _report(wait, samples, cores, granted, pinned):
    row = {"element": "e.bst", "requested_jobs": 4, "resolved_jobs": granted, "work_span_s": 60.0, **SAMPLES[samples]}
    row |= {"serial_wall_s": 0.0, "cpu_sampled_s": 60.0, "serial_cores_line": 1.25}
    row["findings"] = ["pinned_to_one_job"] if pinned else []
    cpu = {"cpu_us": int(cores * 60 * US), "cpu_per_wall_second": cores, "wall_span_s": 60.0, "coverage": 1.0}
    return {"per_element_parallelism": [row], "cpu_time": {"per_element": {"e.bst": {**cpu, **WAIT[wait]}}}}


CHAIN = [{"element_uid": "e.bst", "duration_us": 60 * US, "share_of_path": 0.6, "realizable_saving_us": 30 * US}]


def _correlated(report):
    analysis = {"total_duration_us": 100 * US, "critical_path_detail": CHAIN, "elements": {"e.bst": {}}}
    joined = correlate.correlate(analysis, report, run_context=SimpleNamespace(host_cpu_count=8, host_physical_cores=8))
    (row,) = joined["actionable"]
    return " | ".join(step["text"] for step in row["recommendations"])


@pytest.mark.parametrize("case", CASES, ids=[", ".join(map(str, c)) for c in CASES])
def test_a_full_host_is_the_only_line_or_no_line(case):
    wait, samples, _cores, _granted, pinned = case
    report = _report(*case)
    waited, sampled = wait == "waited", samples == "samples over the line"
    text = _correlated(report)
    assert any(said in text for said in OWN_FAULT) is not (waited or sampled), text
    assert ("for a free core" in text or "other work held" in text or "no core idle" in text) is (waited or sampled)

    result = SimpleNamespace(plane2_report=report, total_duration_us=100 * US, signals={"critical_path_detail": CHAIN})
    found = {f["id"]: json.dumps(f, ensure_ascii=False) for f in _plane2_findings(result)}
    assert not ("jobs-waiting" in found and waited), found
    assert ("other work held the cores" in found.get("jobs-waiting", "")) is ("jobs-waiting" in found and sampled)
    assert not ("below-granted-width" in found and (waited or sampled)), found
    advised = correlate.summarize_plane2_capacity(report, 8)["pinned_elements"]
    assert advised == (["e.bst"] if pinned and not (waited or sampled) else [])


def _topology(crowd):
    """Two builders, `e.bst` then `last.bst` as the chain, and builds beside it."""
    took = {"e.bst": 10, "big.bst": 18, "last.bst": 10, **{f"crowd{i}.bst": 9 for i in range(crowd)}}
    slots, finish, spans = [0, 0], {}, []
    for uid, seconds in took.items():
        start = max(heapq.heappop(slots), finish["e.bst"] if uid == "last.bst" else 0)
        finish[uid] = start + seconds
        heapq.heappush(slots, finish[uid])
        spans.append(topologies._span(uid, start * US, seconds * US))
    elements = [topologies._element(uid, requested_target=uid != "e.bst") for uid in took]
    chain = [topologies._dependency("e.bst", "last.bst")]
    return topologies._build(elements, chain, spans, wall_end_us=max(slots) * US, max_jobs=2)


@pytest.mark.parametrize("slots", [True, False], ids=["slots set the wall", "the chain sets it"])
@pytest.mark.parametrize(("cores", "granted"), [(0.55, 8), (2.0, 8)])
def test_a_chain_saving_is_no_build_saving_where_slots_set_the_wall(tmp_path, slots, cores, granted):
    result = topologies.build_analyzer(tmp_path, _topology(8 if slots else 0)).analyze()
    result.plane2_report = _report("did not wait", "no samples", cores, granted, False)
    analysis = json.loads(format_json(result))
    assert any(f["id"] == "slot-saving-ranking" for f in analysis["findings"]) is slots
    joined = correlate.correlate(analysis, result.plane2_report)
    text = correlate.format_correlation(joined)
    assert ("of the build)" in text) is not slots, text
    assert ("shorten the path, not the build" in text) is slots
    if (cores, granted) == (2.0, 8):
        assert ("below-granted-width" in {f["id"] for f in compute_findings(result)}) is not slots
