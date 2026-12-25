"""`UX-2655`: the jobserver guide says when the pool holds or narrows for memory, in the controller's own causes and bounds."""

import pathlib
import re

from tools.jobserver import controller

REPO = pathlib.Path(__file__).resolve().parents[2]
GUIDES = REPO / "docs" / "guides"
PROTOCOL = REPO / "docs" / "design" / "jobserver-protocol.md"
HEADING = "## When memory is short"


def _section():
    text = (GUIDES / "jobserver.md").read_text(encoding="utf-8")
    assert HEADING in text, "jobserver.md lost its memory section"
    return text.split(HEADING, 1)[1].split("\n## ", 1)[0]


def _actions(text):
    """`{cause: the actions its table row names}`."""
    rows = re.findall(r"^\| `(\w+)` \| ([^|]+) \|", text, re.M)
    return {cause: set(re.findall(r"`(\w+)`", cell)) for cause, cell in rows}


def test_the_table_is_the_controllers_memory_causes_with_the_protocols_actions():
    said = _actions(_section())
    assert set(said) == controller.MEMORY_CAUSES
    protocol = _actions(PROTOCOL.read_text(encoding="utf-8"))
    assert said == {cause: protocol[cause] for cause in said}


def test_the_pressure_bound_is_the_controllers():
    [bound] = re.findall(r"`/proc/pressure/memory` above (\d+)", _section())
    assert float(bound) == controller.JOBSERVER_POOL_MEMORY_PSI_BOUND


def test_a_count_of_checks_is_the_time_it_says():
    [(count, seconds)] = re.findall(r"count of (\d+) is about (\d+) seconds", _section())
    assert int(count) * controller.JOBSERVER_POOL_INTERVAL_S == int(seconds)


def test_the_flags_entry_names_memory_before_the_plan():
    [entry] = [
        line
        for line in (GUIDES / "cli.md").read_text(encoding="utf-8").splitlines()
        if line.startswith("- `bga capture run --jobserver-pool ")
    ]
    without_plan = entry.split("With `--plan`", 1)[0]
    assert "/proc/pressure/memory" in without_plan and "jobserver.md#when-memory-is-short" in without_plan
