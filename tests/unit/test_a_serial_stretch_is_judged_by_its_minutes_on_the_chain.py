"""UX-1402: a critical-path element's serial stretch is judged by its minutes as well as its share.

holds: over the 15% share line the stretch prints; under it with >= 2 min of serial wall it prints too, naming the
minutes line, and "already compute-bound" is refused; under both it reads compute-bound; a group of such elements
names each one's minutes rather than the first member's alone.
"""

import pytest

from bga.correlate import (
    _SERIAL_MINUTES_LINE,
    _SERIAL_SHARE_LINE,
    ElementJoin,
    _plane2_view,
    _recommend,
    format_correlation,
)
from bga.units import US_PER_S

ELEMENT = "bootstrap/gcc.bst"


def _row(serial_wall_s, sampled_s, element=ELEMENT):
    return {
        "element": element,
        "requested_jobs": 4,
        "cpu_sampled_s": sampled_s,
        "cpu_contended_s": 0.0,
        "element_span_s": sampled_s,
        "serial_cores_line": 1.25,
        "serial_wall_s": serial_wall_s,
        "serial_share": serial_wall_s / sampled_s,
        "serial_owners": [{"signature": "/bin/perl -w /bin/autoreconf2.69 -fvi", "wall_s": serial_wall_s}],
    }


def _advice(row):
    view = _plane2_view({"per_element_parallelism": [row]})[row["element"]]
    joined = ElementJoin(
        element=row["element"],
        on_critical_path=True,
        critical_path_share=0.186,
        potential_saving_us=2_000 * US_PER_S,
        saving_share=0.13,
        cores_busy=2.57,
        requested_jobs=view.get("requested_jobs"),
        serial_stretch=view.get("serial_stretch"),
    )
    return {step["id"]: step["text"] for step in _recommend(joined)}


def test_a_share_over_the_line_prints_the_stretch():
    advice = _advice(_row(60.0, 300.0))
    assert "already-compute-bound" not in advice, advice
    assert f"over the {_SERIAL_SHARE_LINE * 100:.1f}% line" in advice["serial-stretch"], advice


def test_two_minutes_under_the_share_line_prints_the_stretch_and_refuses_compute_bound():
    # fdsdk 783dba2b's bootstrap/gcc.bst: 292 s serial of 2098.7 s decided, 13.9%.
    advice = _advice(_row(292.0, 2098.7))
    assert "already-compute-bound" not in advice, advice
    text = advice["serial-stretch"]
    assert "4.9 min of its 35.0 min sampled" in text and "(13.9%)" in text, text
    assert "over the 2.0 min line" in text and "% line" not in text, text


def test_exactly_two_minutes_is_on_the_line_and_prints_it():
    text = _advice(_row(_SERIAL_MINUTES_LINE / US_PER_S, 2_000.0))["serial-stretch"]
    assert "2.0 min of its 33.3 min sampled" in text and "over the 2.0 min line" in text, text


@pytest.mark.parametrize("serial_wall_s", [30.0, _SERIAL_MINUTES_LINE / US_PER_S - 1e-6])
def test_under_both_lines_reads_compute_bound(serial_wall_s):
    advice = _advice(_row(serial_wall_s, 2_000.0))
    assert "serial-stretch" not in advice and "already-compute-bound" in advice, advice


def test_a_group_names_each_members_minutes():
    entries = []
    for element, wall_s in (("components/_private/gcc-base.bst", 174.2), (ELEMENT, 292.2)):
        view = _plane2_view({"per_element_parallelism": [_row(wall_s, 2_100.0, element)]})[element]
        entries.append(
            {
                "element": element,
                "recommendations": [{"id": "serial-stretch", "text": f"{element}'s own text"}],
                "cpu_coverage": 1.0,
                "requested_jobs": 4,
                "serial_stretch": view["serial_stretch"],
            }
        )
    coverage = {"joined_elements": 2, "plane1_elements": 2, "plane2_elements": 2, "plane1_only_with_impact": []}
    text = format_correlation({"actionable": entries, "coverage": coverage, "note": "-"}).split("What to do next")[1]
    assert "gcc-base.bst 2.9 min (8.3%)" in text and "bootstrap/gcc.bst 4.9 min (13.9%)" in text, text
