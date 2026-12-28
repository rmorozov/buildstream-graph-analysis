"""UX-2356: `graviton_arms.sh`'s `shares()` reads the ticket count and the two shares from the v4 report, never the
dropped `jobserver_ledger`. The controller's `final` row carries its in-memory `tickets_booked` (a refused ticket
row cannot undercount it); `jobserver_pool.tickets_booked` publishes it, None when unmeasured. Real `shares()`.
"""

import json
import os
import pathlib
import re
import subprocess

import pytest

from tools.jobserver import _io, report_block
from tools.jobserver import controller as controller_mod

REPO = pathlib.Path(__file__).resolve().parents[2]
ARMS = REPO / "examples/11-serial-giant/graviton_arms.sh"
CEILING = 4


def _controller(tmp_path, tickets):
    _, vault, _ = _io.open_jobserver(CEILING, str(tmp_path))
    ledger = tmp_path / "ledger.jsonl"
    paths = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem"), "patched": True}
    if tickets:
        os.mkfifo(tmp_path / "tickets")
        paths["tickets"] = os.open(tmp_path / "tickets", os.O_RDWR | os.O_NONBLOCK)
    return controller_mod.PoolController(vault, CEILING, CEILING, str(ledger), paths), ledger


def _pool_block(ledger):
    capture = {
        "jobserver": CEILING,
        "jobserver_seed": CEILING - 1,
        "jobserver_auth": "fd",
        "jobserver_pool_mode": "dynamic",
        "capacity": CEILING,
        "jobserver_ledger_path": str(ledger),
        "jobserver_status_path": None,
        "plan_path": None,
        "broker_status_path": None,
        "element_kinds_present": True,
        "jobserver_decisions_path": None,
        "jobserver_wrappers": [],
    }
    return report_block(capture)["jobserver_pool"]


def _shares(tmp_path, report):
    path = tmp_path / "cap.json"
    path.write_text(json.dumps(report), encoding="utf-8")
    script = f'eval "$(sed -n "/^shares() {{/,/^}}/p" {ARMS})"; shares {path}'
    env = os.environ | {"PYTHONPATH": str(REPO)}
    return subprocess.run(["bash", "-c", script], capture_output=True, text=True, env=env, check=True).stdout.strip()


def _v4(pool, shares=None):
    report = {"schema": "plane2/v4", "jobserver": CEILING, "jobserver_pool": {"mode": "dynamic", "capacity": 1} | pool}
    if shares is not None:
        report |= {
            "jobserver_shares": shares,
            "jobserver_admission_wait_by_element": {},
            "jobserver_pool_series": [],
            "jobserver_rows_rejected": {"admission_wait": 0, "tick": 0},
        }
    return report


def test_a_refused_ticket_row_still_publishes_the_booked_count(tmp_path, monkeypatch):
    pc, ledger = _controller(tmp_path, tickets=True)
    pc._posted = ("busy_over", "busy 5>capacity 1")  # a ticket out, nobody reads it: the scheduler spent it
    real = controller_mod._append_row
    monkeypatch.setattr(
        controller_mod, "_append_row", lambda path, row: None if row.get("from") == "ticket" else real(path, row)
    )
    pc.stop()
    rows = [json.loads(line) for line in ledger.read_text().splitlines() if line.strip()]
    assert not [row for row in rows if row.get("from") == "ticket"], "the ticket row was refused"
    assert pc.tickets_booked == 1
    assert _pool_block(ledger)["tickets_booked"] == 1


def test_no_ticket_fifo_publishes_none_not_zero(tmp_path):
    pc, ledger = _controller(tmp_path, tickets=False)
    pc.stop()
    assert _pool_block(ledger)["tickets_booked"] is None


def test_no_final_row_publishes_none(tmp_path):
    _pc, ledger = _controller(tmp_path, tickets=True)
    assert _pool_block(ledger)["tickets_booked"] is None


def test_a_row_without_the_key_publishes_none(tmp_path):
    ledger = tmp_path / "ledger.jsonl"
    ledger.write_text(json.dumps({"event": "final", "source": "controller", "ceiling": 4}) + "\n", encoding="utf-8")
    assert _pool_block(ledger)["tickets_booked"] is None


def test_the_arms_line_prints_the_published_count_and_shares(tmp_path):
    shares = {"tokens_idle_share": 0.25, "tokens_starved_share": 0.5, "ticks": 8}
    line = _shares(tmp_path, _v4({"tickets_booked": 1}, shares))
    assert "idle 0.25 starved 0.50" in line
    assert "admit" not in line and "rank" not in line
    assert line.endswith("tickets 1")


def test_the_arms_line_reads_unmeasured_as_a_dash_never_a_zero(tmp_path):
    line = _shares(tmp_path, _v4({"tickets_booked": None}))
    assert "idle - starved -" in line
    assert line.endswith("tickets -")
    assert "0.00" not in line
    assert _shares(tmp_path, _v4({})).endswith("tickets -")


def test_a_later_broker_row_without_the_key_does_not_hide_the_controllers_count(tmp_path):
    ledger = tmp_path / "ledger.jsonl"
    rows = [
        {"event": "final", "source": "controller", "ceiling": 4, "tickets_booked": 2},
        {"event": "final", "source": "broker", "ceiling": 4},
    ]
    ledger.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    assert _pool_block(ledger)["tickets_booked"] == 2


def test_the_unread_final_row_carries_the_booked_count_too(tmp_path, monkeypatch):
    pc, ledger = _controller(tmp_path, tickets=True)
    pc._posted = ("busy_over", "busy 5>capacity 1")
    monkeypatch.setattr(controller_mod, "_count_tokens", lambda fd: None)  # a vault nothing can count
    pc.stop()
    (final,) = [
        row
        for row in map(json.loads, filter(str.strip, ledger.read_text().splitlines()))
        if row.get("event") == "final"
    ]
    assert final["balanced"] is None and final["vault"] is None, "the early-return row"
    assert final["tickets_booked"] == 1
    assert _pool_block(ledger)["tickets_booked"] == 1


def test_the_grant_leg_runs_off_auto_and_patched():
    script = ARMS.read_text(encoding="utf-8")
    leg = script.split("\n    grant)", 1)[1].split(";;", 1)[0]
    assert re.findall(r"^\s*build (\S+) ", leg, re.M) == ["off", "auto", "patched"]


@pytest.mark.parametrize("path", ["examples/11-serial-giant/graviton_arms.sh", ".github/workflows/ci.yml"])
def test_no_lab_script_asks_for_the_removed_mode(path):
    asked = re.findall(r"BGA_ADMISSION|PILOT_ADMISSION\W+on", (REPO / path).read_text(encoding="utf-8"))
    assert asked == []
