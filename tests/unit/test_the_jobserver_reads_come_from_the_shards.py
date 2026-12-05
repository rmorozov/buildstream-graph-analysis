"""UX-1440: the jobserver's two readers are answered by the shards' own pairing pass.

`read_jobserver_tool_pids` and `read_pid_to_element` each re-streamed and re-paired
the whole raw log on one core after the report; each shard now returns the same
three answers, and the parent unions, maxes and keeps the highest-ranked writer
per pid. 248,545 processes, `--jobserver` readers: the post-report part
(see the task file) -> a merge of the shards' dicts; the report's sha unchanged.
"""

import pathlib
import pickle
import re

import pytest

from tests.unit.test_the_records_parse_in_pid_shards import _log
from tools import bst_native_build_tracer as tracer

SANDBOXES = {"inv-a": ("a.bst", 0), "inv-b": ("b.bst", 1), "inv-c": ("c.bst", 2), "inv-u": ("unknown", 3)}


def _line(kind, pid, box, ts, src="hook", cmd="/usr/bin/cc x.c", ppid=1):
    element, _ = SANDBOXES[box]
    head = f"{kind} pid={pid} ppid={ppid} ts={ts:.6f} element={element} inv={box} src={src}"
    return f"{head} exit=0 utime=0.1 stime=0.0 maxrss_kb=9 cmd={cmd}" if kind == "END" else f"{head} cmd={cmd}"


def _capture(path):
    """Pids recycled across sandboxes, each way the serial pass's last writer can differ from the other orders."""
    log = [
        # pid 5: two sandboxes each end it, then open it again; the opens come last in the order their
        # keys were first seen (a, then b), not in the order they started (b's before a's)
        _line("START", 5, "inv-a", 1, cmd="/usr/bin/make -j4"),
        _line("START", 5, "inv-b", 2),
        _line("END", 5, "inv-b", 3),
        _line("END", 5, "inv-a", 4, cmd="/usr/bin/make -j4"),
        _line("START", 5, "inv-b", 5),
        _line("START", 5, "inv-a", 6, cmd="/usr/bin/ninja"),
        # pid 7: a's closed record, then c's pid reused under a new parent (an open record), then closed
        _line("START", 7, "inv-a", 7),
        _line("END", 7, "inv-a", 8),
        _line("START", 7, "inv-c", 9),
        _line("START", 7, "inv-c", 10, ppid=2),
        _line("END", 7, "inv-c", 11, ppid=2),
        # pid 9: the last writer is an `unknown` element, which no reader keeps
        _line("START", 9, "inv-a", 12),
        _line("END", 9, "inv-a", 13),
        _line("START", 9, "inv-u", 14),
        _line("END", 9, "inv-u", 15),
        # pid 11: both streams of one process, then another sandbox's
        _line("START", 11, "inv-b", 16, src="spine"),
        _line("START", 11, "inv-b", 17),
        _line("END", 11, "inv-b", 18),
        _line("END", 11, "inv-b", 19, src="spine"),
        _line("START", 11, "inv-a", 20, cmd="/usr/bin/gmake all"),
        _line("END", 11, "inv-a", 21, cmd="/usr/bin/gmake all"),
        # pid 13: started c, b, a and ended c, b, a: the last END is a's, the last START c's
        _line("START", 13, "inv-a", 22),
        _line("START", 13, "inv-b", 23),
        _line("START", 13, "inv-c", 24),
        _line("END", 13, "inv-c", 25),
        _line("END", 13, "inv-b", 26),
        _line("END", 13, "inv-a", 27),
    ]
    path.write_text("".join(text + "\n" for text in log))
    return str(path)


def _with_tools(path):
    """`_log`'s exec chains end in `make`, so its pids hold jobserver tokens."""
    path = pathlib.Path(path)
    path.write_text(path.read_text().replace("cmd=/usr/bin/cc1 u", "cmd=/usr/bin/make u"))
    return str(path)


class _Pool:
    """`_Workers` without the processes: each shard's two phases (UX-1439) here, each handoff pickled."""

    def __init__(self, path):
        self.path = path

    def start(self, job, shard=0, shards=1):
        return None if job == "opens" else tracer._FoldShard(self.path, shard, shards, reads=job == "reads")

    @staticmethod
    def parsed(work):
        return pickle.loads(pickle.dumps(work.parse()))

    @staticmethod
    def share(value):
        return pickle.dumps(value)

    @staticmethod
    def send(work, shared):
        work.resolved = pickle.loads(shared)

    @staticmethod
    def result(work):
        return None if work is None else pickle.loads(pickle.dumps(work.fold(work.resolved)))

    def close(self):
        pass


def _serial(path):
    return (*tracer.read_jobserver_tool_pids(path), tracer.read_pid_to_element(path))


def _from_shards(path, shards):
    merged, _counts, _parsed = tracer.parse_records(path, shards, _Pool(path), correlating=False, reads=True)
    return merged.reads.finish()


@pytest.fixture(params=["held", "random"])
def log(request, tmp_path):
    if request.param == "held":
        return _capture(tmp_path / "plane2.log")
    return _with_tools(_log(tmp_path / "random.log"))


def test_the_fixture_holds_what_it_claims(tmp_path):
    tool_pids, ends, pid_to_element = _serial(_capture(tmp_path / "plane2.log"))
    assert pid_to_element == {5: "b.bst", 7: "c.bst", 9: "a.bst", 11: "a.bst", 13: "a.bst"}
    assert tool_pids == {"a.bst": {5, 11}}
    assert ends["a.bst"] == 27_000_000 and ends["c.bst"] == 25_000_000
    random_tools = _serial(_with_tools(_log(tmp_path / "r.log")))[0]
    assert random_tools and len(random_tools) > 3, "the random log has no jobserver tools"


@pytest.mark.parametrize("shards", [1, 2, 3, 4, 5, 6, 7, 8])
def test_the_shards_answer_what_the_readers_do(log, shards):
    assert _from_shards(log, shards) == _serial(log)


@pytest.mark.parametrize("shards", [2, 3, 4])
def test_a_pid_in_two_shards_keeps_the_serial_last_writer(tmp_path, monkeypatch, shards):
    """A shard per sandbox, as a re-sharded parse would cut it: every recycled pid is in several."""

    def by_sandbox(line, count):
        return SANDBOXES[re.search(r"inv=(\S+)", line).group(1)][1] % count

    log = _capture(tmp_path / "plane2.log")
    monkeypatch.setattr(tracer, "_route", by_sandbox)
    want = _serial(log)
    pids = [set(_shard_pids(log, shard, shards)) for shard in range(shards)]
    assert any(len(pids[a] & pids[b]) for a in range(shards) for b in range(a)), "no pid spans two shards"
    assert _from_shards(log, shards) == want


def _shard_pids(log, shard, shards):
    return tracer.shard_records(log, shard, shards, reads=True)[4].pids


def test_the_report_is_the_same_with_the_reads_taken(log, monkeypatch):
    monkeypatch.setattr(tracer, "parallel_workers", lambda path: 3)
    monkeypatch.setattr(tracer, "_Workers", _Pool)
    alone = tracer.load_and_summarize(log)
    reads = tracer.JobserverReads()
    assert tracer.load_and_summarize(log, jobserver_reads=reads) == alone
    assert reads.finish() == _serial(log)


def test_worker_processes_take_the_reads(tmp_path, monkeypatch):
    log = _with_tools(_log(tmp_path / "plane2.log"))
    monkeypatch.setattr(tracer, "parallel_workers", lambda path: 3)
    reads = tracer.JobserverReads()
    tracer.load_and_summarize(log, jobserver_reads=reads)
    assert reads.finish() == _serial(log)


@pytest.mark.parametrize("phase", ["parsed", "result"])
def test_a_failed_worker_gives_its_reads_in_process(log, monkeypatch, phase):
    """Phase A failing (`parsed`) redoes the shard's parse here; phase B failing (`result`) keeps A's reads."""
    monkeypatch.setattr(tracer, "parallel_workers", lambda path: 3)
    failed = (lambda started: None) if phase == "parsed" else (lambda started: (started[0].wait(), None)[1])
    monkeypatch.setattr(tracer._Workers, phase, staticmethod(failed))
    reads = tracer.JobserverReads()
    tracer.load_and_summarize(log, jobserver_reads=reads)
    assert reads.finish() == _serial(log)


@pytest.mark.parametrize("workers", [1, 3])
def test_no_pass_over_the_log_is_added(log, monkeypatch, workers):
    """The log is opened as often with the reads as without: the readers are not run, or run again."""
    monkeypatch.setattr(tracer, "parallel_workers", lambda path: workers)
    monkeypatch.setattr(tracer, "_Workers", _Pool)
    opened = []
    real = tracer._open_maybe_gzipped
    monkeypatch.setattr(tracer, "_open_maybe_gzipped", lambda path, *rest: opened.append(path) or real(path, *rest))
    tracer.load_and_summarize(log)
    without, opened[:] = len(opened), []
    for name in ("read_jobserver_tool_pids", "read_pid_to_element"):
        monkeypatch.setattr(tracer, name, lambda *a: pytest.fail("the readers re-stream the log"))
    reads = tracer.JobserverReads()
    tracer.load_and_summarize(log, jobserver_reads=reads)
    assert len(opened) == without
    assert reads.finish()[2]


def test_the_post_build_path_calls_neither_reader():
    import ast
    import inspect

    called = {
        node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, "attr", "")
        for node in ast.walk(ast.parse(inspect.getsource(tracer.main)))
        if isinstance(node, ast.Call)
    }
    assert not called & {"read_jobserver_tool_pids", "read_pid_to_element"}
    assert {"JobserverReads", "finish"} <= called


def test_a_shard_asked_for_nothing_returns_what_it_always_did(log):
    assert len(tracer.shard_records(log, 0, 2)) == 4
    assert isinstance(tracer.shard_records(log, 0, 2, reads=True)[4], tracer.JobserverReads)


@pytest.mark.parametrize("shards", [1, 2])
def test_an_open_record_on_the_first_line_still_ranks_after_a_closed_one(tmp_path, shards):
    """Line 0 opens a pid that never ends; a later record of it closes: serial yields the closed one first."""
    log = [_line("START", 5, "inv-a", 1), _line("START", 5, "inv-b", 2), _line("END", 5, "inv-b", 3)]
    path = tmp_path / "plane2.log"
    path.write_text("".join(text + "\n" for text in log))
    assert _serial(str(path))[2] == {5: "a.bst"}
    assert _from_shards(str(path), shards) == _serial(str(path))
