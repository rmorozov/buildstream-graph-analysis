"""UX-1564: a hook record never reads as `argv=whole` over a command it does not carry.

A head past the 8 KB line cuts the element's name, then the invocation's, and is labelled `argv=cut`; a short
write leaves a record without its newline, which every reader of hook records refuses, the analysis's shards too.
"""

import os
import shutil
import subprocess

import pytest

from tools import bst_native_build_tracer as tracer

CC = shutil.which("cc") or shutil.which("gcc")
pytestmark = pytest.mark.skipif(CC is None, reason="no C compiler on PATH")
ARGV = ["/bin/true", "xyz", "-j8"]


@pytest.fixture(scope="module")
def hook(tmp_path_factory):
    out = tmp_path_factory.mktemp("hook") / "hook.so"
    subprocess.run([CC, "-shared", "-fPIC", "-O2", "-o", str(out), tracer._HOOK_C, "-ldl"], check=True)
    return str(out)


def _records(hook, log, argv, element, **extra):
    env = dict(os.environ, BST_TRACE_LOG=str(log), BST_TRACE_ELEMENT=element, BST_TRACE_INVOCATION="none")
    env.pop("MAKEFLAGS", None)
    env.update(extra, LD_PRELOAD=hook)
    subprocess.run(argv, env=env, check=True)
    return log.read_bytes()


def test_a_head_past_the_line_is_labelled_cut_never_whole(hook, tmp_path):
    reached = set()
    for n in range(8060, 8150):
        log = tmp_path / f"{n}.log"
        data = _records(hook, log, ARGV, "e" * n)
        assert data.endswith(b"\n"), n
        for raw in data.split(b"\n")[:-1]:
            assert len(raw) < 8192, n
            head = tracer._parse_event_head(raw.decode())
            assert head is not None, (n, raw[-40:])
            element, cmd, framing = head[2], head[7], head[-1]
            assert framing in ("whole", "cut"), (n, raw[-40:])
            if framing == "whole":
                assert cmd == " ".join(ARGV), (n, raw[-40:])
            if len(element) < n:
                reached.add(raw[:3])
    assert reached == {b"STA", b"END"}, "the sweep never reached a head past the line"


def test_a_head_past_the_line_cuts_the_invocation_too_and_is_still_written(hook, tmp_path):
    for n in (5, 9000):
        log = tmp_path / f"{n}.log"
        data = _records(hook, log, ARGV, "e" * n, BST_TRACE_INVOCATION="i" * 9000)
        assert data.endswith(b"\n") and data.count(b"\n") == 2, (n, data[-60:])
        events = tracer.parse_trace_log(data.decode())
        assert [e["event"] for e in events] == ["START", "END"], (n, data[-60:])
        assert all(e["cmd"] == "" and e["invocation"].startswith("iii") for e in events), n
        assert "cpu_us" in events[1], ("the END's rusage was cut", data[-200:])


def _cut_start(hook, tmp_path, before=b"", **extra):
    """The hook's own START for `make -j16`, ended where a full disk ended it: inside `-j16`, no newline."""
    whole = _records(hook, tmp_path / "whole.log", ["/bin/sh", "-c", ":", "make", "-j16"], "e.bst", **extra)
    start = whole.split(b"\n")[0]
    assert start.startswith(b"START ") and start.endswith(b"cmd=/bin/sh -c : make -j16")
    log = tmp_path / "trace.log"
    log.write_bytes(before + start[: start.index(b"-j16") + 3])
    return log


def test_a_short_written_record_is_refused_by_the_readers(hook, tmp_path):
    log = _cut_start(hook, tmp_path)

    assert tracer.parse_trace_log(log.read_text()) == []
    with open(log) as handle:
        assert list(tracer.stream_trace_events(handle)) == []


def test_a_short_written_record_carries_no_auth_to_the_escape_reader(hook, tmp_path):
    fifo = tmp_path / "pool"
    os.mkfifo(fifo)
    log = _cut_start(hook, tmp_path, MAKEFLAGS=f" --jobserver-auth=fifo:{fifo}")
    assert b" jsauth=fifo:" in log.read_bytes()

    assert tracer.read_jobserver_escapes(str(log)) is None


def test_the_analysis_drops_a_cut_final_record_in_every_shard(hook, tmp_path):
    whole = _records(hook, tmp_path / "a.log", ARGV, "a.bst", BST_TRACE_INVOCATION="sandbox-a")
    log = _cut_start(hook, tmp_path, before=whole, BST_TRACE_INVOCATION="sandbox-e")

    assert sum(tracer.shard_records(str(log), shard, 2)[3] for shard in (0, 1)) == 2
    assert tracer.shard_records(str(log))[3] == 2
    assert tracer.load_and_summarize(str(log))["process_count"] == 1
    (tmp_path / "alone").mkdir()
    alone = _cut_start(hook, tmp_path / "alone")
    report = tracer.load_and_summarize(str(alone))  # UX-2632: a report of none, saying what was cut
    assert report["process_count"] == 0 and report["unreadable"]["trace_lines"] == 1
