"""UX-1546: an element name in raw bytes is one key in the jobserver summaries - a ledger row's own `element`
and one the raw log's pid map joins read alike, through the tracer's readers and the streamed ledger."""

from tools import bst_native_build_tracer as tracer
from tools.jobserver.ledger import (
    LedgerRows,
    admission_wait_by_element,
    ledger_reductions,
    summarize_jobserver_holds,
    summarize_jobserver_tokens_by_element,
    summarize_jobserver_waits,
)

NAME = b"e\xff.bst"


def _captured(tmp_path):
    raw, ledger = tmp_path / "raw.log", tmp_path / "ledger.jsonl"
    head = b"pid=5 ppid=1 ts=%s element=" + NAME + b" inv=i src=hook"
    raw.write_bytes(
        b"START " + head % b"1.000000" + b" cmd=/usr/bin/make -j4\n"
        b"END " + head % b"4.000000" + b" exit=0 utime=0.1 stime=0.0 maxrss_kb=9 cmd=/usr/bin/make -j4\n"
    )
    own = b'"pid":5,"inv":"i","element":"' + NAME + b'"'
    joined = b'"pid":5'  # no invocation: the pid map names the element
    ledger.write_bytes(
        b'{"event":"acquire","tool":"ninja",' + own + b',"tokens":2,"want":2,"got":2,"wait_s":0.1,"t":1.5}\n'
        b'{"event":"release","tool":"ninja",' + own + b',"tokens":2,"t":2.0}\n'
        b'{"event":"acquire","tool":"ninja",' + joined + b',"tokens":1,"want":1,"got":1,"wait_s":0.1,"t":2.5}\n'
        b'{"event":"release","tool":"ninja",' + joined + b',"tokens":1,"t":3.0}\n'
        b'{"event":"admission_wait","element":"' + NAME + b'","wait_us":7}\n'
    )
    return str(raw), str(ledger)


def test_one_raw_byte_name_is_one_key(tmp_path):
    raw, ledger = _captured(tmp_path)
    pid_to_element = tracer.read_pid_to_element(raw)
    tool_pids, ends = tracer.read_jobserver_tool_pids(raw)
    with LedgerRows(ledger) as rows:
        by_element, unmapped = summarize_jobserver_tokens_by_element(rows, pid_to_element, tool_pids, ends)
        holds = summarize_jobserver_holds(rows, pid_to_element)
        waits = summarize_jobserver_waits(rows, pid_to_element)
        admission = admission_wait_by_element(rows), ledger_reductions(rows, 4)["jobserver_admission_wait_by_element"]
    assert len(pid_to_element) == 1 and unmapped == 0, (pid_to_element, unmapped)
    assert list(by_element) == list(pid_to_element.values()), by_element
    assert list(holds["by_element"]) == list(pid_to_element.values()), holds
    assert holds["by_element"][pid_to_element[5]]["holds"] == 2, holds
    assert list(waits["by_element"]) == list(pid_to_element.values()), waits
    assert admission == ({pid_to_element[5]: 7},) * 2, admission
