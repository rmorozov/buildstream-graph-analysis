"""UX-3770: what a reused pid, a missed image or a late line leaves in a report is the right process's.

holds: with the spine on, a process whose first image the hook missed is one process and its CPU counts once, whole
or packed; a killed clang driver stays in the count when its pid has another holder; a killed parent's pid used again
leaves the next holder's children their bound; a START line written late moves neither timeline.
"""

import json

import pytest

from tools import bga_timeline, native_trace_to_chrome_trace
from tools.bst_native_build_tracer import (
    PackedRecords,
    compute_cpu_time,
    load_records,
    merge_record_streams,
    parse_trace_log,
    stream_records,
)
from tools.native_trace.slot_memory import SlotMemory
from tools.native_trace.source_subtree import SubtreeCost

BIG = 3 << 20


def _start(pid, ppid, ts, start, cmd, src=""):
    word = f" start={start}" if start else ""
    return f"START pid={pid} ppid={ppid} ts={ts} element=e.bst inv=1{src}{word} cmd={cmd}\n"


def _end(pid, ppid, ts, start, cpu=0.0, src="", held=0):
    word = f" start={start}" if start else ""
    children = "" if src else f" cutime=0.0 cstime=0.0 cmaxrss_kb={held}"
    return (
        f"END pid={pid} ppid={ppid} ts={ts} element=e.bst inv=1{src} utime={cpu} stime=0.0{children} maxrss_kb=9"
        f"{word} cmd=x\n"
    )


def _records(text):
    return sorted(stream_records(parse_trace_log(text)), key=lambda record: record["start_ts"])


SPINE = " src=spine"
#: A static shell reads its script for 2.5 s before it execs recc: the hook's one START is that exec's.
LATE_EXEC = (
    _start(7, 2, 1.0, None, "/bin/sh -c x", SPINE)
    + _start(7, 2, 3.5, None, "recc cc", SPINE)
    + _start(7, 2, 3.5001, 100, "recc cc")
    + _end(7, 2, 5.0, 100, 2.0)
    + _end(7, 2, 5.001, None, 2.0, SPINE)
)


@pytest.mark.parametrize("joined", [merge_record_streams, lambda records: list(PackedRecords.of(records).merged())])
def test_a_process_the_hook_met_at_its_second_image_is_one_and_its_cpu_counts_once(joined):
    records = joined(_records(LATE_EXEC))
    assert [record["coverage"] for record in records] == ["spine+hook"]
    assert compute_cpu_time(records)["total_cpu_us"] == 2_000_000


def test_another_holder_of_the_pid_is_not_joined_to_the_spines_record():
    # the hook's process began 9 s after either image of the spine's
    text = LATE_EXEC.split("START pid=7 ppid=2 ts=3.5001")[0] + _end(7, 2, 5.0, None, 2.0, SPINE)
    text += _start(7, 2, 12.5, 1000, "cc") + _end(7, 2, 13.0, 1000, 1.0)
    assert sorted(r["coverage"] for r in merge_record_streams(_records(text))) == ["hook-only", "spine-only"]


@pytest.mark.parametrize("killed", [False, True])
def test_the_next_holder_at_once_is_not_joined_to_the_one_that_ended(killed):
    text = _start(7, 2, 1.0, None, "./static a", SPINE) + _start(7, 2, 3.5, None, "./static b", SPINE)
    text += "" if killed else _end(7, 2, 3.6, None, 9.0, SPINE)
    text += _start(7, 9, 3.8, None, "cc", SPINE) + _start(7, 9, 3.8001, 380, "cc")
    text += _end(7, 9, 5.0, 380, 1.0) + _end(7, 9, 5.001, None, 1.0, SPINE)
    records = merge_record_streams(_records(text))
    assert [record["coverage"] for record in records] == ["spine-only", "spine+hook"]
    assert compute_cpu_time(records)["total_cpu_us"] == (1_000_000 if killed else 10_000_000)


@pytest.mark.parametrize("holder", ["clang -c /s/b.c", "make"])
def test_a_killed_driver_is_counted_when_its_pid_is_used_again(holder):
    text = _start(50, 2, 1.0, 100, "clang -c /s/a.c") + _start(50, 2, 3.0, 300, holder)
    text += _start(51, 50, 3.1, 310, "clang -cc1 /s/b.c") + _end(51, 50, 4.0, 310) + _end(50, 2, 4.1, 300)
    cost = SubtreeCost()
    for record in _records(text):
        cost.add(record, record["cmd"].split()[0])
    assert cost.finish()["e.bst"]["processes"] == 2


def test_a_killed_shells_pid_used_again_leaves_the_next_ones_link_its_bound():
    text = _start(10, 1, 0.5, 50, "make") + _start(11, 10, 0.6, 60, "make sub")
    text += _start(20, 10, 1.0, 100, "sh a") + _start(21, 20, 1.1, 110, "ld one")
    text += _start(20, 11, 3.0, 300, "sh b") + _start(22, 20, 3.1, 310, "ld two")
    text += _end(11, 10, 9.0, 60, held=BIG) + _end(10, 1, 9.0, 50, held=BIG)
    memory = SlotMemory()
    for record in _records(text):
        memory.add(record, record["cmd"].split()[0])
    keys = memory.report_keys()
    assert {row["binary"]: row["jobs"] for row in keys["job_sizes"]}["ld"] == 2
    assert keys["unsized_binaries"] == []


def _late(lag, start=" start=10000"):
    """An element whose first process began at 100.0 on the START lines' clock and said so `lag` seconds later."""
    lines = [
        f"START pid=2 ppid=1 ts={100.0 + lag} element=e.bst inv=1{start} cmd=sh",
        f"START pid=3 ppid=2 ts=103.0 element=e.bst inv=1{start and ' start=10300'} cmd=cc",
        "END pid=3 ppid=2 ts=104.0 element=e.bst inv=1 utime=0.1 stime=0.0 cmd=cc",
        "END pid=2 ppid=1 ts=105.0 element=e.bst inv=1 utime=0.1 stime=0.0 cmd=sh",
    ]
    return "\n".join(lines) + "\n"


@pytest.mark.parametrize(
    ("lag", "start", "moved"), [(0.0, " start=10000", 0), (1.46, " start=10000", 0), (1.46, "", 1.46)]
)
def test_a_start_line_written_late_moves_no_timeline(tmp_path, lag, start, moved):
    raw, plane1, out = tmp_path / "raw.log", tmp_path / "one.json", tmp_path / "out.json"
    raw.write_text(_late(lag, start))
    begun = {"ph": "B", "cat": "bst-builder", "ts": 5_000_000, "args": {"element": "e.bst", "action": "build"}}
    plane1.write_text(json.dumps([begun]))
    for spans in (bga_timeline.element_spans(str(raw)), bga_timeline._plane2_pass(str(raw))[0]):
        assert spans["e.bst"]["earliest"] == pytest.approx(100.0 + moved)
        offset = bga_timeline._plane1_offset_us([begun], spans, "e.bst")
        assert offset == pytest.approx(5e6 - (100.0 + moved) * 1e6)
    argv = ["combined", str(plane1), str(raw), str(out), "--anchor-element", "e.bst"]
    assert native_trace_to_chrome_trace.main(argv, quiet=True) == 0
    compiled = next(event for event in json.loads(out.read_text()) if event.get("name") == "cc")
    assert compiled["ts"] == pytest.approx(5e6 + (3.0 - moved) * 1e6)
    assert len(load_records(str(raw), merge=False)) == 2


def test_a_suspend_moves_no_start(tmp_path):
    raw = tmp_path / "raw.log"  # an hour asleep: `start=` counts it, `ts` does not
    raw.write_text(_late(0.0) + "START pid=4 ppid=2 ts=110.0 element=e.bst inv=1 start=371000 cmd=ld\n")
    assert bga_timeline.element_spans(str(raw))["e.bst"]["earliest"] == 100.0
