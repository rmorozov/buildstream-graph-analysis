"""UX-3087: a row no shim wrote in the jobserver's decision log, which any sandbox can write to, costs the report, the memory
gate and the broker that row alone, and the report counts it."""

import json
import os
import pathlib
import threading
import types

import pytest

from bga.plane2 import shortfall
from tests.capture_cells import Cell
from tools import bst_native_build_tracer as tracer
from tools.jobserver import broker, memory

GOOD = {
    "element": "good.bst",
    "max_jobs": 4,
    "decision": "joined",
    "kind": "make",
    "policy": "cmake_meson",
    "pid": 11,
    "nonce": "n",
    "build_root": "/buildstream/p/good.bst",
    "start": 5,
}
#: The rest of what a row may hold, for a reader that takes two fields together.
MORE = {"forced_style": "fd", "forced_by": "command_line", "refused": "why", "sandbox_make": "GNU Make 4.3"}
#: No row at all: each is left out and counted.
ODD = {
    "a number in a list": "[1]",
    "a number": "7",
    "null": "null",
    "a list for an element": json.dumps({**GOOD, "element": ["x"], "pid": 12}),
    "an object for an element": json.dumps({**GOOD, "element": {"x": 1}, "pid": 12}),
    "a number for an element": json.dumps({**GOOD, "element": 3, "pid": 12}),
    "no element": json.dumps({"pid": 12, "decision": "joined"}),
    "nested past the parser": "[" * 100_000,
    "an element nested past the parser": '{"element":' + "[" * 100_000,
    "a torn row": '{"element": "to',
}
#: A row, less the one field of a type its writer never gives it.
ODD_FIELDS = {
    "policy": ["make"],
    "decision": {"joined": 1},
    "kind": [1],
    "pid": [12],
    "start": {"a": 1},
    "max_jobs": "many",
    "nonce": ["n"],
    "build_root": ["r"],
    "forced_style": [1],
    "forced_by": {"x": 1},
    "refused": [],
    "candidates": [["x"]],
    "sandbox_make": 4,
}


A_SANDBOX_WRITES = """
import shutil
run_it = t.run_wrapped
def after_rows(project, cmd, out_f, **more):
    shutil.copy({rows!r}, os.path.join(more["env"]["BST_TRACE_BIND_SRC"], "jobserver_decisions.jsonl"))
    return run_it(project, cmd, out_f, **more)
t.run_wrapped = after_rows
"""


def _log(tmp_path, *lines) -> str:
    path = tmp_path / "decisions.jsonl"
    path.write_text("".join(line + "\n" for line in (*lines, json.dumps(GOOD))))
    return str(path)


def _through(tmp_path, monkeypatch, captured, roots) -> tuple:
    """The report's rows and count of a decision log, as the capture reads it: every reader in turn."""
    monkeypatch.setattr(tracer, "_read_make_probe", lambda _path: {"available": True, "version": "GNU Make 4.3"})
    live = tracer.read_jobserver_decisions(captured)
    said = tracer.lto_preflight_warnings(live, "/x/fifo")
    said += tracer.forced_auth_summary(live, "fd:good*", {"good.bst": "fd"}, roots)
    assert any("good.bst" in line for line in said)
    out = str(tmp_path / "out.jsonl")
    tracer.write_decisions_with_sandbox_make(captured, out, "/x/fifo", roots, {"good.bst": "make"})
    return tracer.read_decision_rows(out)


@pytest.mark.parametrize("roots", [None, {"/buildstream/p/good.bst": ["good.bst"]}], ids=["no show", "show"])
@pytest.mark.parametrize("line", ODD.values(), ids=ODD)
def test_a_line_that_is_no_row_is_left_out_and_counted(tmp_path, monkeypatch, line, roots):
    roots = roots and {tracer.build_root_key(root): names for root, names in roots.items()}
    rows, left_out = _through(tmp_path, monkeypatch, _log(tmp_path, line), roots)
    assert [row["element"] for row in rows] == ["good.bst"] and left_out == 1


@pytest.mark.parametrize("field", ODD_FIELDS)
def test_a_field_no_shim_writes_is_absent_from_its_row(tmp_path, monkeypatch, field):
    odd = {**GOOD, **MORE, "element": "odd.bst", "pid": 12, field: ODD_FIELDS[field]}
    rows, left_out = _through(tmp_path, monkeypatch, _log(tmp_path, json.dumps(odd)), None)
    assert [row["element"] for row in rows] == ["odd.bst", "good.bst"] and left_out == 0
    assert field not in rows[0] or rows[0][field] != ODD_FIELDS[field]


def test_every_field_the_shim_and_the_copy_write_is_kept(tmp_path):
    whole = {**GOOD, "element": None, "candidates": ["a.bst"], "qualified": False, "kind_mismatch": True}
    whole |= {"element_unresolved": True, "forced_style": "fd", "forced_by": "command_line", "refused": "why"}
    whole |= {"sandbox_make": "GNU Make 4.3", "auth_style": "fd", "dir_tag": "x", "policy": None, "max_jobs": None}
    assert tracer.read_decision_rows(_log(tmp_path, json.dumps(whole))) == ([whole, GOOD], 0)


@pytest.mark.parametrize("line", [*ODD.values(), json.dumps({**GOOD, "pid": True, "element": "odd.bst"})])
def test_the_gate_reads_the_rows_beside_it(tmp_path, line):
    gate = memory.MemoryGate(str(tmp_path / "trace.log"), _log(tmp_path, line), lambda: None)
    assert gate._sandboxes() == {11: "good.bst"}
    assert memory.joined_load(_log(tmp_path, line), {11: 5}, 8) in (None, [4])


@pytest.mark.parametrize("line", ODD.values(), ids=ODD)
def test_the_broker_reads_the_rows_beside_it(tmp_path, line):
    said, noted = [], []
    fake = types.SimpleNamespace(
        decisions_path=_log(tmp_path, line),
        _decisions_at=broker._START,
        _good_reads=0,
        _decisions_read=0,
        _done_lock=threading.Lock(),
        _live={},
        _log=said.append,
        note_running=lambda element, jobs: noted.append((element, jobs)),
        _claim=lambda element: None,
    )
    assert broker.Broker._scan_decisions(fake)
    assert noted == [("good.bst", 4)] and [row["rows"] for row in said] == [1]


def test_a_capture_whose_sandbox_wrote_each_still_reports_the_others(tmp_path):
    rows = tmp_path / "rows"
    lines = [json.dumps({**GOOD, "pid": os.getpid()}), *ODD.values(), json.dumps({**GOOD, "element": "\ud800"})]
    rows.write_text("".join(line + "\n" for line in lines))
    with Cell(tmp_path, patch=A_SANDBOX_WRITES.format(rows=str(rows)), CELL_SECONDS="1") as cell:
        cell.start()
        assert cell.wait() == 0, cell.said()
        assert "Traceback" not in cell.said() and "raised" not in cell.said(), cell.said()
        report = json.loads(pathlib.Path(cell.out).read_text())
        assert [row["element"] for row in report["jobserver_decisions"]] == ["good.bst", "\ud800"]
        assert report["unreadable"]["decision_rows"] == len(ODD)
        assert f"{len(ODD)} jobserver decision rows" in shortfall(report)[0]
        ledger = pathlib.Path(f"{cell.out}.jobserver_ledger.jsonl").read_text()
        assert "TypeError" not in ledger and "RecursionError" not in ledger, ledger
