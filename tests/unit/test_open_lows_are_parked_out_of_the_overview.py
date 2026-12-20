"""`UX-2414`: `--open` is the overview's reading - High and Medium, the Lows one parked-count line.

holds: rules.md#stay-inside-the-declared-scope-a-bug-you-notice-becomes-a-row-a-low-is-taken-after-its-areas-open-highs-or-over-high-why-ux-2414
"""

import pathlib
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))

import dev_close_task as tasks

RED = "\N{LARGE RED CIRCLE}"


def _task(number, priority, area="tools"):
    return (
        f"# UX-{number}: row {number}\n\n**Priority:** {priority} | **Status:** {RED} Not Started"
        f" | **Serves:** nobody | **Topic:** guards | **Area:** {area}\n\n## Motivation\n"
    )


def _backlog(tmp_path):
    scenarios = tmp_path / "scenarios"
    scenarios.mkdir()
    for number, priority, area in (
        (9001, "High", "tools"),
        (9002, "Medium", "tools"),
        (9003, "Low", "tools"),
        (9004, "Low", "tools"),
        (9005, "Low", "bga"),
    ):
        (scenarios / f"UX-{number}-row-{number}.md").write_text(_task(number, priority, area), encoding="utf-8")
    return scenarios


def _open(scenarios, *argv):
    return subprocess.run(
        [sys.executable, str(REPO / "tools/dev_close_task.py"), "--open", *argv, "--scenarios", str(scenarios)],
        capture_output=True,
        text=True,
        cwd=str(REPO),
        timeout=120,
    )


def test_open_lists_high_and_medium_and_parks_the_lows(tmp_path):
    done = _open(_backlog(tmp_path))
    assert done.returncode == 0, done.stderr
    lines = done.stdout.splitlines()
    listed = [one.split("|")[1].strip() for one in lines if one.startswith("| UX-")]
    assert listed == ["UX-9001", "UX-9002"]
    assert lines[-1] == "3 Lows parked, by area: tools 2, bga 1; `--open --lows` lists them"


def test_open_lows_lists_the_parked_ones(tmp_path):
    done = _open(_backlog(tmp_path), "--lows")
    listed = [one.split("|")[1].strip() for one in done.stdout.splitlines() if one.startswith("| UX-")]
    assert listed == ["UX-9003", "UX-9004", "UX-9005"]
    assert "parked" not in done.stdout


def test_the_real_tree_ends_in_the_parked_line():
    done = subprocess.run(
        [sys.executable, str(REPO / "tools/dev_close_task.py"), "--open"],
        capture_output=True,
        text=True,
        cwd=str(REPO),
        timeout=120,
    )
    assert done.returncode == 0, done.stderr
    assert not any(row[4] == "Low" for row in tasks.open_rows() if f"| {row[0]} |" in done.stdout)
    assert done.stdout.splitlines()[-1].endswith("; `--open --lows` lists them")
