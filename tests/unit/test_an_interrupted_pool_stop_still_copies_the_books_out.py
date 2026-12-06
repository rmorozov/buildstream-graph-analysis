"""UX-1537: an interrupt escaping the tracer's `pool.stop()` - at its exit, or in a worker's stop inside it -
still leaves the copied ledger, with its final rows, and the pool's status files in the output, then raises.
UX-1590: a second one anywhere in the teardown cuts at most the raw log's copy, whose kept location the reason
names - a seeded walk over line events, a paced raw copy cut in its step, one at that step's edge, one as the raw
log's reader starts (never published again), a lone one re-sent after the books, and the raw log published before
the status and every small copy.
"""

import json
import os
import random
import re
import signal
import sys

import pytest

from bga import progress
from tests.unit.test_the_pool_owns_its_fds_from_open_to_close import STATUS, STEPS, _Build, _capture
from tools import bst_native_build_tracer as tracer
from tools.jobserver import lifecycle

ROWS = 8  # lines in each file the fake shim writes
SEEDS = 20


def _interrupted_at_exit(monkeypatch):
    real = lifecycle.Pool.stop

    def stop(pool):
        real(pool)
        raise KeyboardInterrupt

    monkeypatch.setattr(lifecycle.Pool, "stop", stop)


def _interrupted_in_broker(monkeypatch):
    def stop(*_args, **_kw):
        raise KeyboardInterrupt

    monkeypatch.setattr(STEPS["broker"], "stop", stop)


@pytest.mark.parametrize("inject", [_interrupted_at_exit, _interrupted_in_broker])
def test_an_interrupted_pool_stop_leaves_the_ledger_and_the_status_out(tmp_path, monkeypatch, inject):
    inject(monkeypatch)
    out = {name: str(tmp_path / f"{name}.json") for name in STATUS}
    ledger = tmp_path / "ledger.jsonl"
    with pytest.raises(KeyboardInterrupt):
        _capture(tmp_path, monkeypatch, _Build(), jobserver_ledger_path=str(ledger), **out)
    rows = [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert [row for row in rows if row.get("event") == "final"], "the books closed in the copy, not the scratch"
    assert all((tmp_path / f"{name}.json").exists() for name in STATUS)


class _Shim(_Build):
    """The build, leaving the raw log, invocations and decisions in the scratch as the shim would."""

    def __call__(self, cmd, cwd=None, env=None, **_kw):
        bind = os.path.dirname(env["BST_TRACE_INVOCATION_LOG"])
        for name in ("trace.log", "invocations.jsonl", "jobserver_decisions.jsonl"):
            with open(os.path.join(bind, name), "w", encoding="utf-8") as handle:
                handle.writelines(json.dumps({"element": f"e{i}.bst"}) + "\n" for i in range(ROWS))
        return super().__call__(cmd, cwd=cwd, env=env)


class _Armed:
    """SIGINT raises only while armed, so a late one never lands in the test's own code."""

    def __init__(self):
        self.on = False

    def __call__(self, signum, frame):
        if self.on:
            raise KeyboardInterrupt

    def disarm(self):
        while True:
            try:
                self.on = False
                return
            except KeyboardInterrupt:
                continue


def _interrupt():
    os.kill(os.getpid(), signal.SIGINT)


def _captured(tmp_path, monkeypatch, trace=None):
    """The capture under a real SIGINT handler (and `trace`); the exception that reached the caller, or None."""
    out = {name: str(tmp_path / f"{name}.json") for name in STATUS}
    out |= {f"{name}_path": str(tmp_path / f"{name}.out") for name in ("jobserver_ledger", "jobserver_decisions")}
    armed, previous, caught = _Armed(), signal.getsignal(signal.SIGINT), None
    signal.signal(signal.SIGINT, armed)
    try:
        armed.on = True
        sys.settrace(trace)
        try:
            _capture(tmp_path, monkeypatch, _Shim(), invocation_log_path=str(tmp_path / "invocation_log.out"), **out)
        finally:
            sys.settrace(None)
            armed.disarm()
    except BaseException as raised:
        caught = raised
    finally:
        signal.signal(signal.SIGINT, previous)
    return caught


def _twice(tmp_path, monkeypatch, at_line=None):
    """A SIGINT at the broker's stop and, when `at_line`, a second at that line event after it; the exception
    the caller saw and the line events from the first to the teardown's last held write."""
    real, lines, span = STEPS["broker"].stop, [None], []

    def stop(self, *args, **kw):
        lines[0] = 0
        _interrupt()
        return real(self, *args, **kw)

    def trace(frame, event, arg):
        if event == "line" and lines[0] is not None:
            lines[0] += 1
            if lines[0] == at_line:
                _interrupt()
        elif event == "return" and frame.f_code.co_name == "_write_pool_status":
            span.append(lines[0])
        return trace

    monkeypatch.setattr(STEPS["broker"], "stop", stop)
    return _captured(tmp_path, monkeypatch, trace), (span or [None])[-1]


def _assert_the_books_are_out(tmp_path, caught):
    for name in STATUS:
        assert json.loads((tmp_path / f"{name}.json").read_text(encoding="utf-8")), f"{name} written"
    ledger = (tmp_path / "jobserver_ledger.out").read_text(encoding="utf-8").splitlines()
    finals = [row for row in map(json.loads, filter(None, ledger)) if row.get("event") == "final"]
    assert finals and finals[-1]["source"] == "broker", "the ledger copy ends in the broker's final row"
    for name in ("jobserver_decisions", "invocation_log"):
        assert len((tmp_path / f"{name}.out").read_text(encoding="utf-8").splitlines()) == ROWS, f"{name} whole"
    refused = getattr(caught, "raw_log_refused", None)
    if refused is None:
        assert len((tmp_path / "trace.log").read_text(encoding="utf-8").splitlines()) == ROWS, "the raw log whole"
        return
    kept = re.search(r"kept at (\S+)$", refused)
    assert kept and len(open(kept[1], encoding="utf-8").read().splitlines()) == ROWS, f"a whole kept log: {refused}"


def test_a_second_interrupt_anywhere_in_the_teardown_cuts_at_most_the_raw_log(tmp_path, monkeypatch):
    (tmp_path / "dry").mkdir()
    with monkeypatch.context() as once:
        caught, lines = _twice(tmp_path / "dry", once)
    assert isinstance(caught, KeyboardInterrupt) and (lines or 0) > 100, f"{caught!r} after {lines} line events"
    _assert_the_books_are_out(tmp_path / "dry", caught)
    for seed in range(SEEDS):
        k = random.Random(seed).randint(1, lines)
        (run := tmp_path / f"seed{seed}").mkdir()
        with monkeypatch.context() as each:
            caught, _ = _twice(run, each, at_line=k)
        assert isinstance(caught, (KeyboardInterrupt, tracer.CaptureInterrupted)), f"seed {seed}, k={k}: {caught!r}"
        _assert_the_books_are_out(run, caught)


def test_a_second_interrupt_in_the_raw_copy_cuts_it_and_names_the_kept_log(tmp_path, monkeypatch):
    real = tracer._copy_into

    def paced(fd, writer):
        real(fd, writer)
        _interrupt()  # the second Ctrl-C, while the copy is still inside its step

    monkeypatch.setattr(tracer, "_copy_into", paced)
    caught, _ = _twice(tmp_path, monkeypatch)
    assert isinstance(caught, tracer.CaptureInterrupted) and "interrupted" in (caught.raw_log_refused or ""), caught
    assert not (tmp_path / "trace.log").exists(), "a cut copy is never left to be parsed as the whole trace"
    _assert_the_books_are_out(tmp_path, caught)


def test_a_second_interrupt_at_the_raw_steps_edge_still_leaves_the_raw_log_and_the_books(tmp_path, monkeypatch):
    real = tracer.publish_raw_log

    def edge(*args, **kw):
        _interrupt()  # inside the step, before the publish's own handler is entered
        return real(*args, **kw)

    monkeypatch.setattr(tracer, "publish_raw_log", edge)
    caught, _ = _twice(tmp_path, monkeypatch)
    assert isinstance(caught, tracer.CaptureInterrupted) and caught.raw_log_refused is None, caught
    _assert_the_books_are_out(tmp_path, caught)


def test_a_second_interrupt_as_the_reader_starts_never_publishes_the_log_again(tmp_path, monkeypatch):
    ready = []

    def reader():
        ready.append((tmp_path / "trace.log").read_bytes())
        if len(ready) == 1:
            _interrupt()  # the second Ctrl-C, as the gzip thread would start reading

    monkeypatch.setattr(progress, "_ON_RAW_LOG_READY", reader)
    caught, _ = _twice(tmp_path, monkeypatch)
    assert isinstance(caught, tracer.CaptureInterrupted) and caught.raw_log_refused is None, caught
    assert len(ready) == 1, f"a log signalled ready is never rewritten under its reader: {len(ready)} publishes"
    assert len(ready[0].splitlines()) == ROWS and (tmp_path / "trace.log").read_bytes() == ready[0]
    _assert_the_books_are_out(tmp_path, caught)


def test_the_raw_log_is_published_before_the_status_and_every_small_copy(tmp_path, monkeypatch):
    order = []

    def recorded(name, real, label=None):
        def call(*args, **kw):
            order.append(label(*args) if label else name)
            return real(*args, **kw)

        monkeypatch.setattr(tracer, name, call)

    recorded("publish_raw_log", tracer.publish_raw_log)
    recorded("_write_pool_status", tracer._write_pool_status)
    recorded("write_decisions_with_sandbox_make", tracer.write_decisions_with_sandbox_make)
    recorded("_copy_regular", tracer._copy_regular, lambda _source, target: os.path.basename(target))
    caught, _ = _twice(tmp_path, monkeypatch)
    assert isinstance(caught, KeyboardInterrupt), caught
    books = {"_write_pool_status", "write_decisions_with_sandbox_make", "jobserver_ledger.out", "invocation_log.out"}
    assert books <= set(order), order
    assert order[0] == "publish_raw_log", f"the raw log first, the one step a second Ctrl-C may cut: {order}"


def test_a_lone_interrupt_over_the_status_write_waits_for_the_books_then_raises(tmp_path, monkeypatch):
    real = tracer._write_pool_status

    def write(*args):
        _interrupt()
        return real(*args)

    monkeypatch.setattr(tracer, "_write_pool_status", write)
    caught = _captured(tmp_path, monkeypatch)
    assert isinstance(caught, KeyboardInterrupt), f"the held interrupt is re-sent once the books are out: {caught!r}"
    _assert_the_books_are_out(tmp_path, caught)
