"""UX-4658: the steps an element's length falls in count every element once and hold all of the time."""

import pytest

from bga.shown import duration_steps

MIN = 60_000_000


@pytest.mark.parametrize(
    "values",
    [[MIN], [500_000, 20_000_000, 2 * MIN, 16 * MIN], [0, 0, 90_000], [3, 5, 90 * MIN], [None, MIN, MIN]],
    ids=["one", "spread", "brief", "long", "a gap"],
)
def test_each_element_is_in_one_step(values):
    took = [value for value in values if value is not None]
    said = duration_steps(values)
    steps = said["steps"]
    assert sum(step["elements"] for step in steps) == len(took)
    assert sum(step["work_us"] for step in steps) == sum(took)
    assert sum(step["work_share"] for step in steps) == pytest.approx(1)
    assert [step["to_us"] for step in steps] == [*(step["from_us"] for step in steps[1:]), None]
    assert steps[0]["from_us"] == 0 and steps[-1]["elements"]


def test_the_long_tail_holds_half_and_no_longer_step_does():
    said = duration_steps([500_000, 20_000_000, 2 * MIN, 6 * MIN, 16 * MIN])
    assert said["long_tail"] == {
        "from_us": 15 * MIN,
        "elements": 1,
        "work_us": 16 * MIN,
        "work_share": 16 * MIN / (500_000 + 20_000_000 + 24 * MIN),
    }


def test_no_time_is_no_steps():
    assert duration_steps([]) == {} == duration_steps([0, None])
