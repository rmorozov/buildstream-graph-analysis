"""UX-1512 review 5: `token.c` writes `BST_TRACE_ELEMENT`'s bytes raw; the shim, the pool and the broker write the
same element JSON-escaped from a `surrogateescape` str. Every reader decodes with `surrogateescape`, so both read
as one str: the broker closes a dead raw-byte holder once, the memory gate keys both files alike, a line splits
only on `\\n`, and the report and the page carry the element without raising.
"""

import base64
import gzip
import json
import os
import re
import shutil

import pytest

from tests.jobserver_harness import Harness
from tools import bga_view
from tools.bst_native_build_tracer import count_memory_psi_withdraws
from tools.jobserver import iter_jsonl_rows, memory, report_block

RAW = os.fsdecode(b"caf\xff.bst")  # the str the shim's env gives; `token.c` writes its bytes, `b"caf\xff.bst"`
GOLDEN = "tests/fixtures/golden/mixed_task_kinds"


def _raw_row(row: dict) -> bytes:
    """A row framed as `token.c` frames it, its element's bytes as they are."""
    return b"\n" + json.dumps(row, ensure_ascii=False).encode("utf-8", "surrogateescape") + b"\n"


@pytest.mark.parametrize("element", ["a.bst", RAW], ids=["utf8", "raw"])
def test_a_sandbox_exit_closes_a_raw_byte_holder_once(tmp_path, monkeypatch, element):
    """The verifier's hold: the broker's tail must key the helper's raw row as the plan keys the element, or the
    exit never closes the holder and the audit refunds its 2 tokens a second time."""
    harness = Harness(tmp_path, monkeypatch, elements=(element,), ceiling=5, admission=False)
    real = harness._append

    def token_c(path, row, torn=False, by=None):
        if path != harness.ledger or row.get("event") not in ("acquire", "release"):
            return real(path, row, torn, by)
        harness._complete_torn(path)
        index = harness.complete.setdefault(path, 0)
        harness.complete[path] += 1
        with open(path, "ab") as handle:
            handle.write(_raw_row(row))
        return index

    harness._append = token_c
    harness.start_sandbox(element)
    harness.admit(element, via=None)
    harness.tick("broker")
    holder = harness.spawn(element)
    harness.take(holder, 2)
    harness.acquire(holder)
    harness.exit_sandbox(element)
    for _ in range(4):
        harness.tick("broker")
    assert (harness.loss.get(("E", element)), harness.refund.get(("E", element))) == (2, 2)
    assert harness.broker._holders.outstanding == {}
    harness.stop()
    final = [row for row in iter_jsonl_rows(harness.ledger) if row.get("event") == "final"]  # the harness's is strict
    assert final[-1]["balanced"] is True
    harness.close()


def test_the_memory_gate_keys_both_writers_alike(tmp_path):
    """The hook's END line and a decision row hold the raw bytes, a second decision row the shim's escape: one key."""
    decisions, trace = tmp_path / "decisions.jsonl", tmp_path / "trace.log"
    decisions.write_bytes(
        _raw_row({"pid": 5, "element": RAW}) + json.dumps({"pid": 6, "element": RAW}).encode() + b"\n"
    )
    trace.write_bytes(b"END pid=7 element=caf\xff.bst maxrss_kb=4 cmd=cc\n")
    gate = memory.MemoryGate(str(trace), str(decisions), lambda: None)
    gate._read_finished()
    assert gate._sandboxes() == memory.follow_sandbox_roots(str(decisions), 0)[0] == {5: RAW, 6: RAW}
    assert gate.finished_peak == {RAW: 4096}


@pytest.mark.parametrize("separator", [" ", "\x85", "\x1c"], ids=["LS", "NEL", "FS"])
def test_the_memory_readers_split_a_line_on_newline_alone(tmp_path, separator):
    """`str.splitlines` also splits on these; written raw inside an element they must not cut its row."""
    element = f"a{separator}b.bst"
    decisions, trace = tmp_path / "decisions.jsonl", tmp_path / "trace.log"
    decisions.write_bytes(_raw_row({"pid": 5, "element": element}))
    trace.write_bytes(f"END pid=7 element={element} maxrss_kb=4 cmd=cc\n".encode())
    gate = memory.MemoryGate(str(trace), str(decisions), lambda: None)
    gate._read_finished()
    assert memory.follow_sandbox_roots(str(decisions), 0)[0] == {5: element}
    assert gate.finished_peak == {element: 4096}


def _capture(tmp_path) -> dict:
    ledger, decisions = tmp_path / "ledger.jsonl", tmp_path / "decisions.jsonl"
    acquire = {"event": "acquire", "tool": "make", "pid": 7, "tokens": 2, "t": 1.0, "inv": "", "pidns": ""}
    ledger.write_bytes(
        _raw_row({**acquire, "element": RAW})
        + b'\n{"action":"withdraw","reason":"memory psi 61.0","t":1.5}\n'
        + _raw_row({**acquire, "event": "release", "t": 2.0, "element": RAW})
    )
    decisions.write_text(json.dumps({"element": RAW, "max_jobs": 8, "decision": "joined", "pid": 9}) + "\n")
    return {
        "jobserver": 4,
        "jobserver_seed": 3,
        "jobserver_auth": "fifo",
        "jobserver_pool_mode": "dynamic",
        "capacity": 4,
        "jobserver_ledger_path": str(ledger),
        "jobserver_status_path": None,
        "plan_path": None,
        "broker_status_path": None,
        "element_kinds_present": True,
        "jobserver_decisions_path": str(decisions),
        "jobserver_wrappers": None,
        "psi_withdraw_counter": count_memory_psi_withdraws,
    }


def test_the_report_block_carries_a_raw_byte_element_as_one_key(tmp_path):
    """The tracer's `report_block` and its `json.dump`: the ledger's raw element and the decision's escaped one are
    one key, and the memory-PSI count reads the ledger without raising."""
    report = json.loads(json.dumps(report_block(_capture(tmp_path))))
    assert set(report["jobserver_tokens_by_element"]) == {row["element"] for row in report["jobserver_decisions"]}
    assert set(report["jobserver_tokens_by_element"]) == {RAW}
    assert report["jobserver_pool"]["memory"]["psi_memory_withdraws"] == 1


def _page_report(html: str) -> dict:
    plain = re.search(r'<script type="application/json" id="bga-report">([\s\S]*?)</script>', html)
    if plain:
        return json.loads(plain.group(1))
    packed = re.search(r'<script type="application/octet-stream" id="bga-report-gz">([\s\S]*?)</script>', html)
    assert packed, "the page carries no report block"
    return json.loads(gzip.decompress(base64.b64decode(packed.group(1))))


def test_the_page_export_carries_a_raw_byte_element(tmp_path, monkeypatch):
    """The report's jobserver keys, on the exported page, round-trip to the same str."""
    run = tmp_path / "run"
    shutil.copytree(GOLDEN, run)
    os.remove(run / "expected_output.json")
    block = json.loads(json.dumps(report_block(_capture(tmp_path))))
    real = bga_view.payloads

    def with_block(*args, **kwargs):
        documents = real(*args, **kwargs)
        documents["report.json"] = {**documents["report.json"], "raw_jobserver": block}
        return documents

    monkeypatch.setattr(bga_view, "payloads", with_block)
    page = tmp_path / "out.html"
    bga_view.export(str(run), str(page), with_trace=False)
    carried = _page_report(page.read_text(encoding="utf-8"))["raw_jobserver"]
    assert set(carried["jobserver_tokens_by_element"]) == {RAW}
