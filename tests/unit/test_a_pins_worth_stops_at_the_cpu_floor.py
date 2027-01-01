"""UX-3418: what removing `notparallel` is worth to the build stops at the build's time above its CPU floor."""

import random
import re
from types import SimpleNamespace

import pytest

from bga import findings
from bga import shown as qty
from bga.correlate import _floor_figures, above_floor_us, correlate
from bga.report import text as report_text

S = 1_000_000


def _pinned(cpu_s, cores=4, total_s=20, worth_s=10, budget=None, slots=False):
    """The pinned step's text: `engine.bst` worth `worth_s` of a `total_s` build that burned `cpu_s` CPU seconds."""
    analysis = {
        "critical_path_detail": [
            {"element_uid": "engine.bst", "duration_us": worth_s * S, "realizable_saving_us": worth_s * S}
        ],
        "total_duration_us": round(total_s * S),
        "findings": [{"id": "slot-saving-ranking"}] if slots else [],
    }
    native = {
        "by_element": {"engine.bst": 1},
        "wall_span_s": total_s,
        "per_element_parallelism": [
            {"element": "engine.bst", "requested_jobs": 1, "resolved_jobs": 1, "findings": ["pinned_to_one_job"]}
        ],
        "cpu_time": {
            "total_cpu_us": round(cpu_s * S),
            "per_element": {
                "engine.bst": {"cpu_us": 8 * S, "cpu_per_wall_second": 0.8, "coverage": 1.0},
                "rest.bst": {"cpu_us": round((cpu_s - 8) * S)},
            },
        },
    }
    context = SimpleNamespace(host_cpu_count=cores, max_jobs=4, cpu_budget=budget)
    joined = correlate(analysis, native, run_context=context)
    (step,) = [r for row in joined["elements"] for r in row["recommendations"] if r["id"] == "pinned-to-one-job"]
    return step


def test_on_a_full_host_the_figure_is_the_time_above_the_floor_and_names_the_busy_cores():
    step = _pinned(cpu_s=64)  # LB_cpu 16 s of 20 s, 3.20 of 4 cores busy
    assert "fixing it is worth at most 4.0 s (20.0% of the build)" in step["text"]
    assert "fixing it is worth up to 10.0 s" not in step["text"]
    for text in (step["text"], step["note"]):  # the element's card carries the note
        assert "No wider build saves more than 4.0 s: the build took 20.0 s" in text
        assert "its measured CPU alone holds 4 cores for 16.0 s" in text
        assert "engine.bst taking no time would save 10.0 s" in text
        assert "3.20 of 4 busy over this run, so a wider build shares them" in text


def test_a_capped_step_on_a_host_with_cores_to_spare_names_none_busy():
    text = _pinned(cpu_s=48)["text"]  # LB_cpu 12 s, 2.40 of 4 cores busy
    assert "worth at most 8.0 s (40.0% of the build)" in text
    assert "already use the cores" not in text


def test_a_step_that_prices_the_path_gets_no_sentence_about_the_build():
    text = _pinned(cpu_s=64, slots=True)["text"]  # slots set the wall: the step says what the path loses
    assert "fixing it shortens the path by up to 10.0 s" in text
    assert "No wider build saves" not in text and "at most 4.0 s" not in text


def test_where_the_cpu_fills_the_build_a_step_that_prices_the_path_loses_its_figure():
    text = _pinned(cpu_s=80, slots=True)["text"]  # LB_cpu 20 s of 20 s
    assert "a wider build is not expected to shorten this build" in text
    assert "shortens the path" not in text and "10.0 s" not in text


def test_on_an_idle_host_the_step_is_what_it_was():
    text = _pinned(cpu_s=16)["text"]
    assert "fixing it is worth up to 10.0 s (50.0% of the build)" in text
    assert text.endswith("at least 2.0 s (8.0 s of measured CPU over the host's 4 cores)")
    assert "at most" not in text and "already use the cores" not in text


def test_with_no_core_count_there_is_no_floor_and_no_cap():
    text = _pinned(cpu_s=64, cores=None)["text"]
    assert "fixing it is worth up to 10.0 s (50.0% of the build)" in text
    assert text.endswith("That worth is an upper bound, engine.bst taking no time")


@pytest.mark.parametrize("cpu_s", [80, 100], ids=["at-the-floor", "over-it"])
def test_a_floor_that_fills_the_build_prints_no_worth_and_does_not_send_to_notparallel(cpu_s):
    step = _pinned(cpu_s=cpu_s)
    for text in (step["text"], step["note"]):
        assert "the measured CPU already fills the cores, so a wider build is not expected to shorten" in text
        assert "notparallel" not in text and "fixing it" not in text and "10.0 s" not in text
    assert step["text"].startswith("on the critical path, but runs at only")


def test_a_budget_the_run_went_past_leaves_the_hosts_floor():
    text = _pinned(cpu_s=64, budget=3)["text"]  # 3.20 busy over a budget of 3: not enforced, so 4 cores
    assert "worth at most 4.0 s" in text and "holds 4 cores for 16.0 s" in text
    assert "the measured CPU already fills" in _pinned(cpu_s=60, budget=3)["text"]  # 3.00 busy: held to 3


def test_the_figures_printed_subtract():
    text = _pinned(cpu_s=49.6, total_s=17.15, worth_s=7)["text"]  # 17.15 s prints "17.1 s", the floor "12.4 s"
    said = re.search(r"worth at most ([\d.]+) s .* the build took ([\d.]+) s .* 4 cores for ([\d.]+) s", text)
    assert round(float(said[2]) - float(said[3]), 1) == float(said[1])


def test_a_long_build_keeps_the_room_that_its_minutes_round_away():
    """Codex on PR 531: 5,470 s and 5,435 s both print `1 h 31 min`."""
    text = _pinned(cpu_s=5435 * 4, total_s=5470, worth_s=600)["text"]
    assert "worth at most 35.0 s (0.6% of the build)" in text and "notparallel" in text
    assert "the build took 5470.0 s" in text and "4 cores for 5435.0 s" in text
    assert "at most 25.0 s" in _pinned(cpu_s=5410 * 4, total_s=5435, worth_s=600)["text"]


def test_the_figures_subtract_and_stay_near_the_room_for_any_length():
    draw = random.Random(3418)
    for _ in range(3000):
        total = round(10 ** draw.uniform(4.5, 11))
        floor = total - round(total * 10 ** draw.uniform(-3.2, -0.01))
        most = above_floor_us(total, floor)
        if most:
            build, cpu, room = (qty.as_us(said) for said in _floor_figures(total, floor, most))
            assert build - cpu == room, (total, floor)
            assert abs(room - most) <= max(most * 0.05, 1000), (total, floor)


def _capacity(lb_cpu_us, worth_s=7, total_s=17):
    result = SimpleNamespace(
        capacity_recommendation={"pinned_elements": ["engine.bst"]},
        slot_savings={"pinned": {"saving_us": worth_s * S}},
        total_duration_us=total_s * S,
        floors={} if lb_cpu_us is None else {"lb_cpu_us": lb_cpu_us},
    )
    return [fix["replayed_delta_us"] for fix in findings._capacity_fixes(result) if "notparallel" in fix["step"]]


def test_the_capacity_bound_runs_pin_fix_is_held_at_the_same_floor():
    assert _capacity(12 * S) == [5 * S]
    assert _capacity(None) == [7 * S], "no Plane 2, no floor"
    assert _capacity(1 * S) == [7 * S]
    assert _capacity(17 * S) == [], "a build at its floor has no saving to offer"


def _plane2(saturated):
    return {"cores_busy": 3.4, "host_cpu_count": 4, "saturated": saturated, "pinned_elements": ["engine.bst"]}


def _hint(saturated, lb_cpu_us=None):
    result = SimpleNamespace(
        plane2_capacity=_plane2(saturated), total_duration_us=17 * S, floors={"lb_cpu_us": lb_cpu_us}
    )
    return findings._plane2_capacity_hint(result, "resource_wait_us")


def test_the_report_calls_the_pin_free_capacity_only_beside_free_cores():
    assert "cannot contend" not in _hint(True) and "a wider build shares them" in _hint(True)
    assert "cannot contend with itself" in _hint(False)


def test_at_the_floor_the_report_does_not_send_to_notparallel():
    assert "remove `notparallel`" not in _hint(True, 17 * S)
    assert "already fills the cores" in _hint(True, 17 * S)
    assert "remove `notparallel`" in _hint(True, 12 * S)


def _card(saturated, lb_cpu_us=None):
    recommendation = {
        "recommended_builders": 4,
        "builders": 4,
        "binding_constraint": "CPU",
        "host_cpu_count": 4,
        "cores_busy": 3.4,
        "native_max_jobs": 4,
        "builders_change": 0,
        "constraints": [{"name": "CPU", "allows": 4, "reason": "-"}],
        "pinned_elements": ["engine.bst"],
        "verdict": "Keep 4 builders.",
        "caveat": "-",
    }
    result = SimpleNamespace(
        capacity_recommendation=recommendation,
        plane2_capacity=_plane2(saturated),
        signals={},
        total_duration_us=17 * S,
        floors={"lb_cpu_us": lb_cpu_us},
    )
    (card,) = findings._capacity_recommendation_finding(result)
    return card


def test_at_the_floor_the_capacity_card_does_not_step_to_notparallel():
    assert "Remove `notparallel`" in _card(True, 12 * S)["step"]["text"]
    card = _card(True, 17 * S)
    assert "notparallel" not in card["step"].get("text", "")
    assert "already fills the cores" in " ".join(card["detail"])


@pytest.mark.parametrize("saturated", [True, False], ids=["full-host", "free-cores"])
def test_the_pin_is_called_free_capacity_only_beside_free_cores(saturated):
    card = _card(saturated)
    said = " ".join(card["detail"])
    sweep = " ".join(report_text._plane2_knee_caveat(_plane2(saturated), 5))
    for printed in (said, sweep):
        assert "engine.bst asked its native build for -j1" in printed
        assert ("Free capacity you already have" in printed) is not saturated
        assert ("gains less than on free ones" in printed) is saturated
    # Both advise the same fix: the detail sizes it, the step names it.
    assert "Remove `notparallel` from engine.bst" in card["step"]["text"]
