"""`UX-2414`: a Low scheduled or closed over an open High of its own area is named, and `--move` refuses it.

holds: rules.md#stay-inside-the-declared-scope-a-bug-you-notice-becomes-a-row-a-low-is-taken-after-its-areas-open-highs-or-over-high-why-ux-2414
"""

import pathlib
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))

import dev_close_task as tasks

RED = "\N{LARGE RED CIRCLE}"


def _task(number, priority, area="tools", status=f"{RED} Not Started"):
    return (
        f"# UX-{number}: row {number}\n\n**Priority:** {priority} | **Status:** {status}"
        f" | **Serves:** nobody | **Topic:** guards | **Area:** {area}\n\n## Outcome\n\nmeasured.\n"
    )


@pytest.fixture
def backlog(tmp_path, monkeypatch):
    scenarios = tmp_path / "scenarios"
    scenarios.mkdir()
    for number, priority, area, status in (
        (9001, "High", "tools", f"{RED} Not Started"),
        (9002, "High", "bga", f"{RED} Not Started"),
        (9003, "Low", "tools", f"{RED} Not Started"),
        (9004, "Low", "tools", f"{RED} Not Started"),
        (9005, "Medium", "tools", f"{RED} Not Started"),
        (9006, "High", "viewer", "\N{LARGE YELLOW CIRCLE} In Progress"),
        (9007, "Low", "viewer", f"{RED} Not Started"),
        (9008, "Low", "docs", f"{RED} Not Started"),
        (9009, "High", "docs", "\N{WHITE CIRCLE} Deferred"),
    ):
        (scenarios / f"UX-{number}-row-{number}.md").write_text(_task(number, priority, area, status), encoding="utf-8")
    monkeypatch.setattr(tasks, "SCENARIOS", scenarios)
    monkeypatch.setattr(tasks, "CLOSED", scenarios / "closed.md")
    return scenarios


def _cli(scenarios, *argv):
    return subprocess.run(
        [sys.executable, str(REPO / "tools/dev_close_task.py"), *argv, "--scenarios", str(scenarios)],
        capture_output=True,
        text=True,
        cwd=str(REPO),
        timeout=120,
    )


def test_a_low_is_outranked_by_the_open_highs_of_its_area_only(backlog):
    assert tasks.outranked(["UX-9003", "UX-9004", "UX-9005", "UX-9008"]) == {
        "UX-9003": ["UX-9001"],
        "UX-9004": ["UX-9001"],
    }


def test_a_new_low_with_no_area_is_a_check_problem(backlog):
    (backlog / "UX-9010-row-9010.md").write_text(_task(9010, "Low").replace(" | **Area:** tools", ""), encoding="utf-8")
    assert any(p.startswith("UX-9010:") and "names no **Area:**" in p for p in tasks.area_problems())
    (backlog / "UX-2000-row-2000.md").write_text(_task(2000, "Low").replace(" | **Area:** tools", ""), encoding="utf-8")
    assert not any(p.startswith("UX-2000:") for p in tasks.area_problems())


def test_an_in_progress_high_outranks_too(backlog):
    assert tasks.outranked(["UX-9007"]) == {"UX-9007": ["UX-9006"]}


def test_a_deferred_high_does_not_outrank(backlog):
    assert tasks.outranked(["UX-9008"]) == {}


def test_a_high_in_the_batch_does_not_outrank(backlog):
    assert tasks.outranked(["UX-9003", "UX-9001"]) == {}


def test_a_closed_high_does_not_outrank(backlog):
    assert _cli(backlog, "UX-9001", "--move", "--note", "x").returncode == 0
    assert tasks.outranked(["UX-9003"]) == {}


def test_open_with_ids_exits_1_naming_the_highs(backlog):
    done = _cli(backlog, "--open", "UX-9003", "UX-9008")
    assert done.returncode == 1
    assert "UX-9003" in done.stdout and "UX-9001" in done.stdout
    assert "UX-9008" not in done.stdout
    assert _cli(backlog, "--open", "UX-9003", "UX-9001").returncode == 0


def test_move_refuses_an_outranked_low_and_writes_nothing(backlog):
    done = _cli(backlog, "UX-9003", "--move", "--note", "found")
    assert done.returncode == 2
    assert "UX-9001" in done.stderr and "--over-high" in done.stderr
    assert not (backlog / "closed").exists()
    assert RED in (backlog / "UX-9003-row-9003.md").read_text(encoding="utf-8")


def test_over_high_closes_it_and_the_reason_lands_in_the_closed_row(backlog):
    done = _cli(backlog, "UX-9003", "--move", "--note", "found", "--over-high", "the High waits on a decision")
    assert done.returncode == 0, done.stderr
    rows = tasks.closed_rows()
    assert len(rows) == 1 and len(rows[0].split("|")) == 8
    assert "over open High: the High waits on a decision" in rows[0]


def test_a_batch_with_the_high_in_it_needs_no_reason(backlog):
    done = _cli(backlog, "UX-9003", "--note", "a", "UX-9001", "--note", "b", "--move")
    assert done.returncode == 0, done.stderr
    assert "over open High" not in "".join(tasks.closed_rows())


def test_a_batch_with_an_outranked_low_writes_nothing(backlog):
    done = _cli(backlog, "UX-9005", "--note", "a", "UX-9004", "--note", "b", "--move")
    assert done.returncode == 2
    assert not (backlog / "closed").exists()
