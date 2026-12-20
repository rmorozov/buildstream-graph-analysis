"""`UX-1515`: `jobserver_pool.decisions` counts the controller's rows by (action, cause) and its direction reversals."""

import ast
import os
import pathlib
import re
import types

from tools import jobserver
from tools.jobserver import CONTROLLER_CAUSES, REVERSAL_TICKS, report_block

REPO = pathlib.Path(__file__).resolve().parents[2]
CEILING = 8
BAND = 3.5  # within [capacity - 1, capacity]
OVER = 5.0
LOW = 0.0


def _run(tmp_path, series, seed=4, prepare=None):
    """Tick a real controller through `series` of busy_cores; return its rows and the report's `decisions`."""
    _path, fd, _tokens = jobserver.open_jobserver(CEILING, str(tmp_path), seed=seed)
    ledger = tmp_path / "ledger.jsonl"
    paths = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-memory-psi"), "seed": seed}
    controller = jobserver.PoolController(fd, CEILING, capacity=4, ledger_path=str(ledger), psi_paths=paths)
    if prepare:
        prepare(controller, fd)
    rows = [controller.tick(busy_cores=busy, psi_some10=0.0, psi_mem10=0.0) for busy in series]
    capture = {
        "jobserver": CEILING,
        "jobserver_seed": seed,
        "jobserver_auth": "fd",
        "jobserver_pool_mode": "dynamic",
        "capacity": 4,
        "jobserver_ledger_path": str(ledger),
        "jobserver_status_path": None,
        "plan_path": None,
        "broker_status_path": None,
        "element_kinds_present": True,
        "jobserver_decisions_path": None,
        "jobserver_wrappers": None,
        "pid_to_element": {},
        "tool_pids": {},
        "element_ends": {},
        "psi_withdraw_counter": lambda _path: 0,
    }
    return rows, report_block(capture)["jobserver_pool"]["decisions"]


def _counts(decisions):
    return {(row["action"], row["cause"]): row["count"] for row in decisions["by_cause"]}


def test_an_alternating_run_reports_its_reversals(tmp_path):
    rows, decisions = _run(tmp_path, [LOW, LOW, OVER, LOW, LOW, OVER, LOW, LOW, OVER])
    assert [row["action"] for row in rows] == ["hold", "add", "withdraw", "hold", "add", "withdraw"] + [
        "hold",
        "add",
        "withdraw",
    ]
    assert decisions["reversals"] == 5
    assert _counts(decisions) == {
        ("hold", "streak"): 3,
        ("add", "underload"): 3,
        ("withdraw", "busy_over"): 3,
    }


def test_a_steady_climb_reports_none(tmp_path):
    rows, decisions = _run(tmp_path, [LOW] * 8, seed=1)
    assert [row["action"] for row in rows].count("add") == 6
    assert decisions["reversals"] == 0
    assert _counts(decisions)[("add", "underload")] == 6


def test_a_flip_after_more_than_the_window_is_no_reversal(tmp_path):
    (tmp_path / "in").mkdir()
    (tmp_path / "out").mkdir()
    inside = [LOW, LOW] + [BAND] * (REVERSAL_TICKS - 1) + [OVER]
    assert _run(tmp_path / "in", inside)[1]["reversals"] == 1
    outside = [LOW, LOW] + [BAND] * REVERSAL_TICKS + [OVER]
    assert _run(tmp_path / "out", outside)[1]["reversals"] == 0


def test_a_withdrawal_that_found_every_token_held_is_no_move(tmp_path):
    def hold_every_token(controller, fd):
        original = controller._handle_underload

        def underload(busy):
            result = original(busy)
            if result[0] == "add":
                os.read(fd, CEILING)
            return result

        controller._handle_underload = underload

    rows, decisions = _run(tmp_path, [LOW, LOW, OVER], prepare=hold_every_token)
    assert [row["action"] for row in rows] == ["hold", "add", "withdraw_held"]
    assert decisions["reversals"] == 0
    assert _counts(decisions)[("withdraw_held", "busy_over")] == 1


def test_a_memory_gate_withhold_names_its_cause(tmp_path):
    def gate(controller, fd):
        os.read(fd, CEILING)  # the vault is empty, so the idle-token check does not answer first
        controller.memory_gate = types.SimpleNamespace(
            withhold=lambda pool: ("rss_over", "rss 2x6>1+0"), over=lambda pool: False
        )

    rows, decisions = _run(tmp_path, [LOW, LOW], prepare=gate)
    assert [(row["action"], row["cause"]) for row in rows] == [("hold", "streak"), ("hold", "rss_over")]
    assert _counts(decisions)[("hold", "rss_over")] == 1


def test_every_row_names_a_cause_from_the_closed_tuple(tmp_path):
    rows, decisions = _run(tmp_path, [LOW, LOW, OVER, BAND, LOW, LOW, OVER, OVER, OVER, OVER, OVER, OVER])
    assert {row["cause"] for row in rows} <= set(CONTROLLER_CAUSES)
    assert {cause for _action, cause in _counts(decisions)} <= set(CONTROLLER_CAUSES)
    assert "pool_floor" in {row["cause"] for row in rows}  # the run reached the floor: pool 4 -> 0


def test_the_report_names_the_rule(tmp_path):
    _rows, decisions = _run(tmp_path, [LOW])
    assert f"within {REVERSAL_TICKS} control rows" in decisions["rule"]


def _literal(node):
    return {node.value} if isinstance(node, ast.Constant) and isinstance(node.value, str) else set()


def _written_causes():
    """Every string literal a controller step or the memory gate puts in the cause position."""
    causes = set()
    module = ast.parse((REPO / "tools/jobserver/controller.py").read_text(encoding="utf-8"))
    controller = next(n for n in module.body if isinstance(n, ast.ClassDef) and n.name == "PoolController")
    for method in (n for n in controller.body if isinstance(n, ast.FunctionDef)):
        if method.name not in ("tick", "_handle_overload", "_handle_underload", "_handle_in_band", "_own_demand"):
            continue
        for node in ast.walk(method):
            if isinstance(node, ast.Return):  # `a or (action, cause, reason)` returns its fallback tuple too
                values = node.value.values if isinstance(node.value, ast.BoolOp) else [node.value]
                for value in values:
                    if isinstance(value, ast.Tuple) and len(value.elts) == 3:
                        causes |= _literal(value.elts[1])
            elif isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Tuple):
                names = [ast.unparse(elt) for elt in node.targets[0].elts]
                if "cause" in names and isinstance(node.value, ast.Tuple):
                    causes |= _literal(node.value.elts[names.index("cause")])
    memory = ast.parse((REPO / "tools/jobserver/memory.py").read_text(encoding="utf-8"))
    gate = next(n for n in memory.body if isinstance(n, ast.ClassDef) and n.name == "MemoryGate")
    withhold = next(n for n in gate.body if isinstance(n, ast.FunctionDef) and n.name == "withhold")
    for node in ast.walk(withhold):
        if isinstance(node, ast.Return) and isinstance(node.value, ast.Tuple) and len(node.value.elts) == 2:
            causes |= _literal(node.value.elts[0])
        elif isinstance(node, ast.Return) and isinstance(node.value, ast.IfExp):
            causes |= _literal(node.value.body.elts[0]) if isinstance(node.value.body, ast.Tuple) else set()
    return causes


def test_every_cause_a_step_writes_is_in_the_tuple_and_the_reverse():
    written = _written_causes()
    assert written == set(CONTROLLER_CAUSES), (
        sorted(written - set(CONTROLLER_CAUSES)),
        sorted(set(CONTROLLER_CAUSES) - written),
    )


def test_the_protocol_page_lists_the_causes():
    text = (REPO / "docs/design/jobserver-protocol.md").read_text(encoding="utf-8")
    section = re.search(r"^### Controller causes\n(.*?)(?=^#{2,3} |\Z)", text, re.S | re.M)
    assert section, "the protocol page has no '### Controller causes' section"
    assert set(re.findall(r"^\| `([a-z_]+)` \|", section.group(1), re.M)) == set(CONTROLLER_CAUSES)
