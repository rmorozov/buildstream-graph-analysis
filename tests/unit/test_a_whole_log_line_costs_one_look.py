"""UX-3780: what every shard does to every line, and every event, stays one look.

248,545 processes, one shard of four, one core: the parse 5.2 s -> 4.5 s, the fold 1.40 s -> 1.27 s, against 3.3 s
and 0.8 s on 2a97919a1; the report's sorted-key sha256 unchanged.
"""

import math
import os.path

import pytest

from tests.unit.test_the_records_parse_in_pid_shards import _log
from tools import bst_native_build_tracer as tracer
from tools.native_trace import recc_cost

START = "START pid=3 ppid=2 ts=1.500000000 element=a.bst inv=7 cmd=cc -c x.c\n"
CUT = "START pid=4 ppid=2 ts=1.60" + START


def _counted(monkeypatch, name):
    calls, real = [], getattr(tracer, name)
    monkeypatch.setattr(tracer, name, lambda line: calls.append(line) or real(line))
    return calls


@pytest.mark.parametrize("shards", [1, 3])
def test_a_whole_line_is_never_searched_for_a_second_record(tmp_path, monkeypatch, shards):
    log, calls = _log(tmp_path / "raw.log"), _counted(monkeypatch, "_last_record")
    for shard in range(shards):
        tracer.shard_records(log, shard, shards)
    assert calls, "the log carries wrapped commands, whose later lines are searched"
    assert [line for line in calls if line.startswith(tracer._HEADS)] == []


def test_a_line_two_records_share_still_is(tmp_path, monkeypatch):
    log = tmp_path / "raw.log"
    log.write_text(CUT)
    calls = _counted(monkeypatch, "_last_record")
    store, _durations, counts, events = tracer.shard_records(str(log), 0, 1)
    assert calls == [CUT] and (len(store), events, counts["unreadable"]) == (1, 1, 1)


HEADS = [
    START,
    START.replace("inv=7", "inv=none"),
    START.replace(" inv=7", ""),
    START.replace("element=a.bst ", ""),
    START.replace("START", "END"),
    START.replace("inv=7 ", "inv=7"),
    START.replace(" inv=7", " src=spine inv=7"),
    START.replace("element=a.bst", "element="),
    START.replace("cc -c", "cc inv=9 -c"),
    START.replace(" inv=7", "").replace("cc -c", "cc inv=9 -c"),
    START.replace("ts=1.5", "cmd=x ts=1.5"),
    START.replace("pid=3 ", "pid=3  "),
    START.replace("inv=7", "inv="),
    START.replace(" cmd=cc -c x.c", ""),
]


@pytest.mark.parametrize("line", HEADS)
def test_the_short_route_reads_the_sandbox_the_general_one_reads(monkeypatch, line):
    short = tracer._sandbox_of(line)
    monkeypatch.setattr(tracer, "_ROUTED_HEAD", lambda _line: None)
    assert short == tracer._sandbox_of(line)


def test_the_hooks_own_head_takes_the_short_route():
    assert tracer._ROUTED_HEAD(START)[1] == "7"


@pytest.mark.parametrize(
    "field, value, kept",
    [
        ("utime", 1.0, True),
        ("utime", math.nan, False),
        ("cstime", math.inf, False),
        ("stime", tracer._SECONDS_MAX / 2, False),
        ("minflt", tracer._INT_MAX - 1, True),
        ("minflt", tracer._INT_MAX, False),
        ("ts", math.nan, False),
        ("ts", -tracer._SECONDS_MAX, False),
        ("pid", tracer._INT_MAX, False),
        ("ppid", -tracer._INT_MAX, False),
        ("start", tracer._INT_MAX, False),
    ],
)
def test_each_number_of_a_line_is_still_bounded(field, value, kept):
    record, rusage = {"pid": 3, "ppid": 2, "ts": 1.5}, {"utime": 0.5, "maxrss_kb": 4}
    (record if field in ("ts", "pid", "ppid", "start") else rusage)[field] = value
    assert tracer._in_range(record, rusage) is kept


@pytest.mark.parametrize("path", ["cc", "/usr/bin/cc", "", "/usr/bin/", "a//b", "/"])
def test_the_folds_name_is_the_basename(path):
    assert recc_cost._name(path) == os.path.basename(path)
