"""UX-1572: an element over half the wall that keeps its host busy says what 8, 16 and 32 cores would buy it.

holds: 120 s serial and 3,750 CPU-s project 345 s at 16 (the serial stretch's CPU is subtracted too); L's figures
(llvm, 3.81 of 4 cores) read 30-45 min at 16 and project no more than their span at 4 (a lower bound); 2.0 of 4 cores
prints "not host-bound" and no projection; the SMT caveat appears only where physical < logical; the not-host-bound step has its own id at info severity; an
undeclared name is never the finding's element; the finding names the longest element; a host of 16 projects only 32;
exactly half the wall projects nothing; the 90% line is inclusive; serial CPU past the CPU clamps to the serial wall; 90% of 13 cores is met.
"""

from types import SimpleNamespace

import pytest

from bga import element_scaling
from bga.correlate import ElementJoin, _plane2_view, _recommend
from bga.findings import FINDING_READERS, _host_saturated_finding
from bga.units import US_PER_S

ELEMENT = "components/llvm.bst"
L = {"cpu_s": 31164.409287, "span_s": 8180.505172, "serial_s": 148.092, "total_s": 8369.683}


def _native(cpu_s, span_s, serial_s, line=1.25, jobs=4):
    return {
        "per_element_parallelism": [
            {
                "element": ELEMENT,
                "requested_jobs": jobs,
                "cpu_sampled_s": span_s,
                "cpu_contended_s": 0.0,
                "element_span_s": span_s,
                "serial_cores_line": line,
                "serial_wall_s": serial_s,
                "serial_share": serial_s / span_s,
                "serial_owners": [],
            }
        ],
        "cpu_time": {
            "per_element": {
                ELEMENT: {"cpu_us": cpu_s * 1e6, "wall_span_s": span_s, "cpu_per_wall_second": cpu_s / span_s}
            }
        },
        "peak_memory": {"per_element": {ELEMENT: {"peak_rss_kb": 2445660}}},
    }


def _project(native, total_s, logical=4, physical=2):
    row = _plane2_view(native)[ELEMENT]
    return element_scaling.project(row, total_s * US_PER_S, logical, physical), row


def _at(projection, cores):
    return next(p["wall_us"] for p in projection["projections"] if p["cores"] == cores) / US_PER_S


def test_the_serial_stretch_cpu_is_subtracted_with_the_serial_wall():
    projection, _ = _project(_native(3750, 1000, 120), 1000, logical=4)
    assert projection["host_bound"]
    assert _at(projection, 16) == pytest.approx(345)


def test_l_reads_thirty_to_forty_five_minutes_at_sixteen_cores():
    projection, _ = _project(_native(L["cpu_s"], L["span_s"], L["serial_s"]), L["total_s"])
    assert 30 * 60 <= _at(projection, 16) <= 45 * 60
    assert [p["cores"] for p in projection["projections"]] == [8, 16, 32]


def test_the_projection_is_a_lower_bound_at_the_cores_it_was_measured_on():
    at_four = element_scaling.projected_wall_us(L["cpu_s"] * 1e6, L["serial_s"] * 1e6, 1.25, 4)
    assert at_four <= L["span_s"] * 1e6


def test_two_of_four_cores_is_not_host_bound_and_projects_nothing():
    projection, _ = _project(_native(2.0 * 1000, 1000, 120), 1000)
    assert not projection["host_bound"] and projection["projections"] == []
    assert element_scaling.scaling_sentence(projection).startswith("not host-bound at 2.00 of 4")


def test_the_ninety_percent_line_is_inclusive_and_85_is_under_it():
    on_line, _ = _project(_native(3.6 * 1000, 1000, 120), 1000)
    under, _ = _project(_native(3.4 * 1000, 1000, 120), 1000)
    assert on_line["host_bound"] and not under["host_bound"]


def test_an_element_under_half_the_wall_or_without_samples_has_no_projection():
    assert _project(_native(3750, 1000, 120), 2100)[0] is None
    native = _native(3750, 1000, 120)
    native["per_element_parallelism"][0].pop("serial_wall_s")
    unknown = _project(native, 1000)[0]
    assert unknown["projections"] == [] and element_scaling.scaling_sentence(unknown) is None


@pytest.mark.parametrize("physical, caveat", [(2, True), (4, False)])
def test_the_smt_caveat_only_where_physical_is_under_logical(physical, caveat):
    projection, _ = _project(_native(L["cpu_s"], L["span_s"], L["serial_s"]), L["total_s"], physical=physical)
    text = element_scaling.scaling_sentence(projection)
    assert "lower bound" in text and "ninja" in text
    assert ("hardware threads" in text) is caveat


def _joined(row):
    return ElementJoin(
        element=ELEMENT,
        on_critical_path=True,
        critical_path_share=0.98,
        potential_saving_us=8000 * US_PER_S,
        saving_share=0.98,
        cores_busy=row["cores_busy"],
        cpu_us=row["cpu_us"],
        requested_jobs=4,
    )


def test_correlate_prints_the_line_on_l_and_stays_quiet_below_the_wall():
    projection, row = _project(_native(L["cpu_s"], L["span_s"], L["serial_s"]), L["total_s"])
    steps = {s["id"]: s["text"] for s in _recommend(_joined(row), None, projection)}
    assert "34.7 min on 16" in steps["host-saturated"]
    assert "host-saturated" not in {s["id"] for s in _recommend(_joined(row))}


def test_the_finding_leads_with_its_number_and_is_readable_by_the_capacity_operator():
    native = _native(L["cpu_s"], L["span_s"], L["serial_s"])
    result = SimpleNamespace(
        plane2_report=native,
        total_duration_us=L["total_s"] * US_PER_S,
        plane2_capacity={"host_cpu_count": 4, "host_physical_cores": 2},
    )
    (finding,) = _host_saturated_finding(result, _plane2_view(native))
    assert finding["title"].startswith("34.7 min at best on 16 cores") and len(finding["title"]) <= 100
    assert FINDING_READERS["host-saturated"] == "capacity-operator"
    assert finding["evidence"]["projected_wall_us"]["16"] == round(
        _at(_project(native, L["total_s"])[0], 16) * US_PER_S
    )


def test_a_host_of_sixteen_projects_only_thirty_two():
    projection, _ = _project(_native(15.2 * 1000, 1000, 120), 1000, logical=16, physical=16)
    assert [p["cores"] for p in projection["projections"]] == [32]


def test_exactly_half_the_wall_is_not_over_half():
    assert _project(_native(1900, 500, 120), 1000)[0] is None
    assert _project(_native(1900, 501, 120), 1000)[0] is not None


def test_serial_cpu_past_the_cpu_clamps_to_the_serial_wall():
    wall = element_scaling.projected_wall_us(100 * US_PER_S, 120 * US_PER_S, 1.25, 16)
    assert wall == 120 * US_PER_S


def test_ninety_percent_of_thirteen_cores_is_host_bound():
    projection, _ = _project(_native(11.7 * 1000, 1000, 120), 1000, logical=13, physical=13)
    assert projection["host_bound"] and [p["cores"] for p in projection["projections"]] == [16, 32]


def test_the_not_host_bound_step_has_its_own_id_at_info_severity():
    projection, row = _project(_native(2.0 * 1000, 1000, 120), 1000)
    steps = {s["id"]: s for s in _recommend(_joined(row), None, projection)}
    assert "host-saturated" not in steps
    assert steps["not-host-bound"]["severity"] == "info"
    assert steps["not-host-bound"]["text"].startswith("not host-bound at 2.00 of 4")


def _result(native, declared, total_s=L["total_s"]):
    return SimpleNamespace(
        plane2_report=native,
        total_duration_us=total_s * US_PER_S,
        plane2_capacity={"host_cpu_count": 4, "host_physical_cores": 2},
        signals={"slack": dict.fromkeys(declared, 0)},
    )


def test_an_undeclared_name_is_never_the_findings_element():
    native = _native(L["cpu_s"], L["span_s"], L["serial_s"])
    row = _plane2_view(native)[ELEMENT]
    plane2 = {"buildstream-build": row}
    assert _host_saturated_finding(_result(native, {ELEMENT}), plane2) == []
    (finding,) = _host_saturated_finding(_result(native, {ELEMENT, "buildstream-build"}), plane2)
    assert finding["elements"] == ["buildstream-build"]


def test_the_finding_names_the_longest_of_two_host_bound_elements():
    native = _native(L["cpu_s"], L["span_s"], L["serial_s"])
    row = _plane2_view(native)[ELEMENT]
    shorter = row | {"wall_span_us": 5000 * US_PER_S, "cpu_us": 5000 * US_PER_S * 3.8, "cores_busy": 3.8}
    plane2 = {"components/other.bst": shorter, ELEMENT: row}
    (finding,) = _host_saturated_finding(_result(native, set(plane2)), plane2)
    assert finding["elements"] == [ELEMENT]


def test_the_ninety_percent_line_itself_is_inclusive():
    row = _plane2_view(_native(3750, 1000, 120))[ELEMENT]
    line = 4 * element_scaling.HOST_BOUND_SHARE - element_scaling._FLOAT_SLACK
    assert element_scaling.project(row | {"cores_busy": line}, 1000 * US_PER_S, 4)["host_bound"]
    assert not element_scaling.project(row | {"cores_busy": line - 1e-6}, 1000 * US_PER_S, 4)["host_bound"]


def _starved_steps(starved_s):
    """2.4 of 4 cores over 1,000 s, `starved_s` of it starved by a sibling against a 4-core uncontended rate."""
    native = _native(2.4 * 1000, 1000, 0.0)
    native["per_element_parallelism"][0] |= {
        "starved_wall_s": starved_s,
        "starved_lost_s": starved_s / 2,
        "uncontended_cores": 4.0,
        "uncontended_reference": "sibling_free",
        "starved_sibling_wall_s": starved_s,
        "starved_sibling_lost_s": starved_s / 2,
        "starved_unattributed_wall_s": 0.0,
        "starved_unattributed_lost_s": 0.0,
        "starved_siblings": [{"element": "components/gcc.bst", "wall_s": starved_s}],
    }
    projection, row = _project(native, 1000)
    joined = _joined(row)
    joined.starved = row["starved"]
    return {s["id"]: s["text"] for s in _recommend(joined, None, projection)}


def test_a_starved_element_is_not_told_more_cores_would_not_help():
    # Codex on #366: 800 s starved prints "about 6.7 min lost" and must not also say more cores would not help.
    steps = _starved_steps(800.0)
    assert "about 6.7 min lost" in steps["starved-by-siblings"], steps
    text = steps["not-host-bound"]
    assert "would not shorten" not in text and "unknown" in text, text
    assert "other work held the cores it lacked for 13.3 min of its 16.7 min" in text, text


def test_starvation_under_the_line_keeps_the_not_host_bound_answer():
    steps = _starved_steps(100.0)
    assert "starved-by-siblings" not in steps and steps["not-host-bound"].endswith("would not shorten it much"), steps
