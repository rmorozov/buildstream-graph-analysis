"""UX-4280: an element that takes long now is judged by its earlier times, also where those were under 2 s."""

import pytest

from bga import by_element
from tests.unit.test_the_band_comes_from_the_class import SECOND

USUAL = {uid: us * SECOND for uid, us in {"a": 60, "b": 50, "c": 40, "d": 30}.items()}


def _judge(now, before, usual=USUAL, speed=1, rule=by_element.BY_CLOCK):
    here = {uid: int(us * speed) for uid, us in usual.items()}
    return by_element.judge({**here, **now}, [{**usual, **before}] * 10, rule=rule)


@pytest.mark.parametrize("rule", [by_element.BY_CLOCK, by_element.BY_CPU])
@pytest.mark.parametrize("before", [0, SECOND, int(1.9 * SECOND)])
def test_one_that_took_a_second_and_takes_90_fails_and_is_named(before, rule):
    found = _judge({"s": 90 * SECOND}, {"s": before}, rule=rule)

    assert by_element.failed(found) and (found["built_n"], found["judged_n"]) == (5, 5)
    assert "`s` 90.0s, usually 2 s or less" in by_element.named_line(found)
    assert "x45" not in by_element.named_line(found), "a ratio to the floor is no measurement"


def test_whole_seconds_do_not_decide():
    """Thirty elements of 1 s that read 2 s: they add nothing."""
    small = [f"s{n}" for n in range(30)]
    found = _judge(dict.fromkeys(small, 2 * SECOND), dict.fromkeys(small, SECOND))
    assert found["ratio"] == 1.0 and not by_element.lines(found)


def test_short_elements_do_not_tell_the_machines_speed():
    small = [f"s{n}" for n in range(30)]
    found = _judge(dict.fromkeys(small, 3 * SECOND), dict.fromkeys(small, SECOND))
    assert found["host_ratio"] == 1.0


def test_a_slow_machine_is_taken_out_of_a_short_time_too():
    """1.5 s is 3 s on a machine half as fast."""
    found = _judge({"s": 3 * SECOND}, {"s": int(1.5 * SECOND)}, speed=2)
    assert next(row for row in found["elements"] if row["element_uid"] == "s")["ratio"] == 1.0


def test_one_short_in_some_builds_has_the_median_of_all():
    history = [{**USUAL, "s": us * SECOND} for us in (1, 1, 1, 1, 1, 1, 10, 10, 10, 10)]
    found = by_element.judge({**USUAL, "s": 10 * SECOND}, history)
    row = next(row for row in found["elements"] if row["element_uid"] == "s")
    assert (row["usual_us"], row["builds_n"], row["stands_out"]) == (2 * SECOND, 10, False)


def test_one_new_in_the_project_is_not_judged():
    found = _judge({"s": 90 * SECOND}, {})
    assert (found["built_n"], found["judged_n"], found["ratio"]) == (5, 4, 1.0)


def test_short_ones_alone_are_too_few_to_know_the_machine():
    found = _judge({"s": 90 * SECOND, "t": 9 * SECOND}, {"s": SECOND, "t": SECOND}, {"a": USUAL["a"], "b": USUAL["b"]})
    assert found["withheld"] == by_element.FEW_ELEMENTS
    assert by_element.why_not(found) == "2 of its 4 elements of 2 s or more took that long before, 3 are needed"


def test_by_cpu_time_the_short_history_is_read_too():
    """The element took under 2 s by the clock in each earlier build, so its CPU times there were left out as well."""
    before, cpu = {**USUAL, "s": SECOND}, by_element.Cpu({**USUAL, "s": SECOND}, "off")
    now = {**USUAL, "s": 90 * SECOND}
    found = by_element.judge_both(now, [before] * 10, by_element.Cpu(now, "off"), [cpu] * 10)
    assert found["judged_by"] == "cpu" and by_element.failed(found) and "`s`" in by_element.named_line(found)
