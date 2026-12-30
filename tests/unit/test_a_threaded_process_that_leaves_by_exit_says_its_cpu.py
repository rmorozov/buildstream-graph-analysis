"""UX-4321: a process with threads that leaves by `_exit` has its CPU in its element's figure and its program's row.

holds: live, within 5% of the kernel's count, waited for by a shell; a reading then a thread's exec counts the CPU once; the
pid's next holder and the log's end close on a reading; the larger of it and the spine's figure stands; its lost last block is still
doubted; it sizes no job for the pool's memory gate; shards and one pass agree; `left_cpu_us` is null in an older log.
"""

import os
import resource
import shutil
import subprocess

import pytest

from tools import bst_native_build_tracer as tracer
from tools.jobserver.memory import _end_fields
from tools.native_trace import bwrap_shim

CC = shutil.which("cc") or shutil.which("gcc")
START = "START pid={pid} ppid=1 ts={ts} element={element} inv={inv} start={start} argv=whole cmd={cmd}\n"
END = "END pid={pid} ppid=1 ts={ts} element={element} inv={inv} utime={cpu} stime=0.0 cutime=0.0 cstime=0.0 maxrss_kb=5{src} start={start} argv=whole cmd={cmd}\n"
LEAVE = " src=leave"


def _line(shape, ts, cmd="ld.lld", *, pid=5, start=7, cpu=0.0, src="", element="e.bst", inv="1"):
    line = shape.format(pid=pid, ts=f"{ts:.9f}", cmd=cmd, start=start, cpu=cpu, src=src, element=element, inv=inv)
    return line.replace(" start=None", "")


def _read(tmp_path, *lines):
    log = tmp_path / "t.log"
    log.write_text("".join(lines))
    return tracer.load_records(str(log))


def _said(records):
    return [(r["cmd"], r["open"], r.get("cpu_us"), r["end_ts"]) for r in records]


def test_a_reading_closes_its_record_at_the_end_of_the_log(tmp_path):
    records = _read(tmp_path, _line(START, 1), _line(END, 3, cpu=2.0, src=LEAVE))
    assert _said(records) == [("ld.lld", False, 2_000_000, 3.0)]


def test_a_threads_exec_after_the_reading_makes_it_void(tmp_path):
    """The kernel's count goes on through the exec: one process, its CPU once."""
    lines = [_line(START, 1, "prog"), _line(END, 3, "prog", cpu=2.0, src=LEAVE), _line(START, 4, "true")]
    ended = _read(tmp_path, *lines, _line(END, 5, "true", cpu=2.5))
    assert _said(ended) == [("true", False, 2_500_000, 5.0)] and ended[0]["exec_chain"] == 2
    assert all(r["open"] and "cpu_us" not in r for r in _read(tmp_path, *lines))  # killed: no figure is the whole


@pytest.mark.parametrize("started", [(7, 9), (None, None), (7, None)], ids=["another start", "none said", "one said"])
def test_the_pids_next_holder_leaves_the_reading_as_the_last_word(tmp_path, started):
    first, then = started
    lines = [_line(START, 1, start=first), _line(END, 3, cpu=2.0, src=LEAVE, start=first)]
    records = _read(tmp_path, *lines, _line(START, 4, "cc", start=then), _line(END, 5, "cc", cpu=1.0, start=then))
    assert _said(records) == [("ld.lld", False, 2_000_000, 3.0), ("cc", False, 1_000_000, 5.0)]


def test_a_reading_whose_start_was_lost_is_no_other_process(tmp_path):
    records = _read(tmp_path, _line(START, 1, "cc", start=3), _line(END, 3, cpu=2.0, src=LEAVE))
    assert _said(records) == [("cc", True, None, None)]


def test_a_reapers_end_keeps_its_instant_and_takes_the_cpu(tmp_path):
    reap = _line(END, 4, src=" src=reap exit=0").replace(
        "utime=0.0 stime=0.0 cutime=0.0 cstime=0.0 maxrss_kb=5", "maxrss_kb=9"
    )
    (record,) = _read(tmp_path, _line(START, 1), _line(END, 3, cpu=2.0, src=LEAVE), reap)
    assert _said([record]) == [("ld.lld", False, 2_000_000, 4.0)]
    assert (record["max_rss_kb"], record["end_source"], record["exit_status"]) == (9, "reap", "0")


def test_the_spines_figure_stands_before_a_reading(tmp_path):
    """A thread's exec of a static program after it: the spine alone saw the rest."""
    spine = [_line(START, 1).replace(" start=7", " src=spine"), _line(END, 9, cpu=10.1, src=" src=spine exit=0")]
    records = _read(tmp_path, _line(START, 1.001), _line(END, 3, cpu=0.1, src=LEAVE), *spine)
    assert _said(records) == [("ld.lld", False, 10_100_000, 9.0)]
    assert tracer.compute_cpu_time(records)["per_element"]["e.bst"]["left_cpu_us"] is None


def test_a_reading_stands_before_the_spines_lost_ticks(tmp_path):
    """A short link: the spine reads whole ticks, and an older bga had that figure, so none of it is said to have come so."""
    spine = [_line(START, 1).replace(" start=7", " src=spine"), _line(END, 3.001, cpu=0.01, src=" src=spine exit=0")]
    records = _read(tmp_path, _line(START, 1.001), _line(END, 3, cpu=0.018, src=LEAVE), *spine)
    assert _said(records) == [("ld.lld", False, 18_000, 3.001)] and records[0]["spine_cpu_us"] == 10_000
    assert tracer.compute_cpu_time(records)["per_element"]["e.bst"]["left_cpu_us"] is None


def test_the_part_that_came_by_a_reading_is_said_and_an_older_log_has_none():
    log = [_line(START, 1), _line(END, 3, cpu=2.0, src=LEAVE), _line(START, 4, pid=6), _line(END, 5, pid=6, cpu=1.0)]
    log += [_line(START, 1, element="f.bst", inv="2"), _line(END, 2, element="f.bst", inv="2", cpu=4.0)]

    def rows(lines):
        records = tracer.pair_events(tracer.parse_trace_log("".join(lines)))
        found = tracer.compute_cpu_time(records)["per_element"]
        return {uid: (row["cpu_us"], row["left_cpu_us"]) for uid, row in found.items()}

    assert rows(log) == {"e.bst": (3_000_000, 2_000_000), "f.bst": (4_000_000, 0)}
    assert rows(log[2:]) == {"e.bst": (1_000_000, None), "f.bst": (4_000_000, None)}


@pytest.mark.parametrize(
    ("rows", "said"), [([True, True], 0), ([True, False], None), ([False], None), ([], None)], ids=str
)
def test_a_capture_that_read_none_says_0_and_one_that_could_not_says_null(tmp_path, rows, said):
    """The shim says that its hook reads them: a build without a threaded leaver is no older bga's."""
    log, rows_log = tmp_path / "t.log", tmp_path / "invocations.jsonl"
    log.write_text(_line(START, 1) + _line(END, 3, cpu=2.0))
    for at, new in enumerate(rows, 1):
        bwrap_shim.record_invocation(str(rows_log), at, "e.bst", **({} if new else {"leavers_read": "no"}))
    report = tracer.load_and_summarize(str(log), invocation_log_path=str(rows_log))
    assert report["cpu_time"]["per_element"]["e.bst"]["left_cpu_us"] == said


@pytest.mark.parametrize("first", [True, False])
def test_the_kernels_count_says_when_it_needed_a_reading(tmp_path, first):
    """An older hook had no count of an element whose sandbox began with its linker, and the review gate must know."""
    shell = [] if first else [_line(START, 0, "sh", pid=2, start=1).replace("ppid=1", "ppid=0")]
    link = [_line(START, 1), _line(END, 3, cpu=2.0, src=LEAVE)]
    done = [] if first else [_line(END, 4, "sh", pid=2, start=1).replace("ppid=1", "ppid=0")]
    row = tracer.compute_cpu_time(_read(tmp_path, *shell, *link, *done))["per_element"]["e.bst"]
    assert row.get("kernel_by_reading") == (True if first else None) and row["kernel_cpu_us"] is not None


def test_sandboxes_read_apart_give_the_records_of_one_pass(tmp_path):
    lines = []
    for at in range(40):
        inv, pid = str(at % 5), 5 + at % 3
        lines += [_line(START, at + 1, f"c{at}", pid=pid, inv=inv, start=at)]
        if at % 4:
            lines += [_line(END, at + 1.5, f"c{at}", pid=pid, inv=inv, start=at, cpu=at, src=LEAVE if at % 2 else "")]
    log = tmp_path / "t.log"
    log.write_text("".join(lines))
    whole, parts = tracer._CpuTime(), [tracer._CpuTime() for _ in range(3)]
    for record in tracer.load_records(str(log)):
        whole.add(record)
    for shard, part in enumerate(parts):
        for record in tracer.shard_records(str(log), shard, 3)[0].merged():
            part.add(record)
    for part in parts[1:]:
        parts[0].absorb(part)
    assert parts[0].finish() == whole.finish() and all(
        whole.finish()["per_element"]["e.bst"][key] for key in ("left_cpu_us", "kernel_by_reading")
    )


def test_a_reading_does_not_vouch_for_the_block_after_it():
    """Killed between the two, what it opened is not known: only the block's own `left=` says so."""
    texts = {src: _line(START, 1) + _line(END, 3, src=src) for src in ("", LEAVE)}
    running = {
        src: len(next(iter(tracer.read_opens(text.splitlines(True))._images.values()))[1])
        for src, text in texts.items()
    }
    assert running == {"": 0, LEAVE: 1}


def test_a_reading_sizes_no_job_for_the_memory_gate():
    assert _end_fields(_line(END, 3)) == ("e.bst", 5 * 1024) and _end_fields(_line(END, 3, src=LEAVE)) is None


BURN = r"""
#define _GNU_SOURCE
#include <pthread.h>
#include <sys/resource.h>
#include <unistd.h>
static void *burn(void *a) {
    struct rusage r;
    do getrusage(RUSAGE_THREAD, &r);
    while (r.ru_utime.tv_sec * 1000000L + r.ru_utime.tv_usec + r.ru_stime.tv_usec < 300000);
    return a;
}
static void *idle(void *a) { for (;;) pause(); return a; }
int main(void) {
    pthread_t t, u;
    pthread_create(&u, 0, idle, 0);
    pthread_create(&t, 0, burn, 0);
    pthread_join(t, 0);
    _exit(0);
}
"""


@pytest.mark.skipif(CC is None, reason="no C compiler on PATH")
def test_a_threaded_leavers_cpu_is_the_kernels_and_its_programs(tmp_path):
    (tmp_path / "burn.c").write_text(BURN)
    hook, log = tmp_path / "hook.so", tmp_path / "t.log"
    subprocess.run([CC, "-shared", "-fPIC", "-O2", "-o", str(hook), tracer._HOOK_C, "-ldl"], check=True)
    subprocess.run([CC, "-O2", "-o", str(tmp_path / "burn"), str(tmp_path / "burn.c"), "-lpthread"], check=True)
    env = {**os.environ, "LD_PRELOAD": str(hook), "BST_TRACE_LOG": str(log)}
    env.update(BST_TRACE_ELEMENT="e.bst", BST_TRACE_INVOCATION="7")
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    subprocess.run(["/bin/sh", "-c", "./burn; ./burn; true"], env=env, cwd=tmp_path, check=True)
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    outside = (after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime) * 1e6
    records = tracer.load_records(str(log))
    cost = tracer.compute_binary_cost(records)["e.bst"]["by_cpu"][0]
    assert sum(r["cpu_us"] for r in records) == pytest.approx(outside, rel=0.05)
    assert (cost["binary"], cost["count"], cost["cpu_us"] >= 600_000) == ("burn", 2, True)
