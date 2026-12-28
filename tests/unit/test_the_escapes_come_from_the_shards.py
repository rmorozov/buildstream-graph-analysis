"""UX-3781: the pool escapes read off the shards' own lines are the one-pass reader's, and need no pass of their own."""

import builtins
import json
import random

import pytest

from tests.unit import test_the_escape_reader_folds_finished_subtrees as trees
from tools import bst_native_build_tracer as tracer

CEILING = 3


def write_capture(tmp_path, seed, boxes=8):
    """A log of random process trees in `boxes` sandboxes that come and go, both writers' lines, some torn or
    spliced, and the ledger that binds some of their pools."""
    rng, ledger, events = random.Random(seed), [], []
    for nth in range(boxes // 2):
        rows, shift = [], rng.choice((0.0, 20.0, 150.0, 400.0))
        for ts, rank, kind, sandbox, payload in trees._random_heads(rng, "log", ledger=rows):
            events.append((ts + shift, rank, kind, f"{sandbox}{nth}", payload))
        ledger += [{**row, "inv": f"{row['inv']}{nth}"} for row in rows]
    events.sort(key=lambda event: event[:2])
    lines = []
    for ts, _rank, kind, sandbox, payload in events:
        if kind == "S":
            element, pid, ppid, _start, cmd, auth, _framing, number = payload
            head = f"START pid={pid} ppid={ppid} ts={ts:.6f} element={element} inv={sandbox}"
            line = f"{head}{f' jsauth={auth}' if auth else ''} start={number} argv=whole cmd={cmd}\n"
        else:
            pid, _end, cpu = payload
            used = "" if cpu is None else f" utime={cpu / 1e6:.6f} stime=0.000000"
            head = f"END pid={pid} ppid=1 ts={ts:.6f} element=e.bst inv={sandbox}"
            line = f"{head}{used} argv=whole cmd=x\n"
        odd = rng.random()
        if odd < 0.02:
            line = line[: rng.randrange(5, len(line))] + line  # cut short, and the next record on its line
        lines.append(line)
        lines += [f"{head} start=1 src=spine cmd=x\n"] * rng.choice((0, 1, 1, 9))
        if 0.1 < odd < 0.12:  # what the residue names: a bare `-j` in an assignment
            pid = 20000 + len(lines)
            lines.append(
                f"START pid={pid} ppid=1 ts={ts:.6f} element=e.bst inv={sandbox} argv=whole cmd=make MAKEFLAGS=-j\n"
            )
        if odd > 0.97:
            lines.append("/usr/include/stdio.h\n")
    lines.append("START pid=1 ppid=1 ts=9")
    log, book = tmp_path / f"plane2-{seed}.log", tmp_path / f"ledger-{seed}.jsonl"
    log.write_text("".join(lines))
    book.write_text("".join(json.dumps(row) + "\n" for row in ledger))
    return str(log), str(book)


def whole(log, book):
    notes: dict = {}
    return json.dumps([tracer.read_jobserver_escapes(log, book, CEILING, "staged", notes), notes])


def sharded(log, book, shards, windows=None):
    reads = tracer.JobserverReads()
    for shard in range(shards):
        work = tracer._FoldShard(log, shard, shards, reads=True, windows=windows, escapes=(book, CEILING))
        reads.merge(work.parse()[4])
    notes: dict = {}
    return json.dumps([tracer.said_escapes(reads.escapes, "staged", notes), notes])


@pytest.mark.parametrize("limits", [(1024, 65536), (4, 30)], ids=["today's limits", "sandboxes go stale"])
def test_any_shard_count_finds_the_escapes_of_one_pass(tmp_path, monkeypatch, limits):
    monkeypatch.setattr(tracer.pool_escapes, "IDLE_LINES", limits[0])
    monkeypatch.setattr(tracer.pool_escapes, "STALE_LINES", limits[1])
    found = bare = 0
    for seed in range(12):
        log, book = write_capture(tmp_path, seed)
        one = whole(log, book)
        found += one.count('"reason"')
        kept = tmp_path / f"hook-{seed}.log"
        kept.write_text("".join(line for line in open(log) if " src=spine cmd=" not in line))
        assert whole(str(kept), book) == one, "the spine's lines age no sandbox"
        bare += json.loads(one)[1]["bare_j_count"]
        for shards in (1, 2, 3, 8):
            shared = {"a0": [0.0, 200.0]} if seed % 2 else None  # a shim pid two sandboxes had: the rows keep the pid
            assert sharded(log, book, shards, shared) == one, (seed, shards)
    assert found > 50 and bare > 50, "the logs hold too few escapes to compare"


def test_a_child_that_ended_before_the_first_pool_was_named_keeps_its_cpu(tmp_path):
    """A shell runs a compiler, then becomes the make that is the escape: the compiler's END is before any `jsauth=`."""
    head, log = "element=e.bst inv=a", tmp_path / "early.log"
    log.write_text(
        f"START pid=10 ppid=1 ts=1.0 {head} start=1 argv=whole cmd=sh -c x\n"
        f"START pid=11 ppid=10 ts=2.0 {head} start=2 argv=whole cmd=gcc -c x.c\n"
        f"END pid=11 ppid=10 ts=5.0 {head} utime=2.500000 stime=0.500000 argv=whole cmd=gcc\n"
        f"START pid=10 ppid=1 ts=6.0 {head} jsauth=none start=1 argv=whole cmd=make -j8\n"
        f"END pid=10 ppid=1 ts=9.0 {head} utime=0.100000 stime=0.000000 argv=whole cmd=make\n"
    )
    (row,) = tracer.read_jobserver_escapes(str(log), None, CEILING, "staged", {})["e.bst"]
    assert (row["pid"], row["descendant_cpu_us"], row["descendant_cpu_measured"]) == (10, 3_000_000, 1)


def test_a_worker_that_dies_loses_no_escape(tmp_path):
    log, book = write_capture(tmp_path, 3)
    asked, pool = (book, CEILING), tracer._Workers(log, escapes=(book, CEILING))
    try:
        started, start = [], pool.start

        def one_dies(*args):
            started.append(start(*args))
            if len(started) == 2:
                started[1][0].kill()
                started[1][0].wait()
            return started[-1]

        pool.start = one_dies
        reads = tracer.parse_records(log, 3, pool, reads=True, escapes=asked)[0].reads
    finally:
        pool.close()
    notes: dict = {}
    assert json.dumps([tracer.said_escapes(reads.escapes, "staged", notes), notes]) == whole(log, book)


def test_the_report_opens_the_log_once_for_records_and_escapes(tmp_path, monkeypatch):
    log, book = write_capture(tmp_path, 1)
    opened, really = [], builtins.open

    def counted(path, mode="r", *args, **kwargs):
        opened.append((path, mode))
        return really(path, mode, *args, **kwargs)

    one = json.loads(whole(log, book))[0]
    monkeypatch.setattr(builtins, "open", counted)
    reads = tracer.JobserverReads((book, CEILING))
    report = tracer.load_and_summarize(log, jobserver_reads=reads)
    tracer.report_escapes(report, CEILING, log, book, None, reads.escapes)
    text = [mode for path, mode in opened if path == log and "b" not in mode]
    assert report["jobserver_escapes"] == one
    assert len(text) == 2, "the records' pass and the opened files', nothing else"
