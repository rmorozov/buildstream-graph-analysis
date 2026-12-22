"""UX-1931, with UX-1825 and UX-2432: one owner takes SIGHUP, SIGINT and SIGTERM from a capture's entry to its exit.

Each cell is a whole capture over `tests/capture_cells.py`'s fake `bst`, whose casd ignores all three."""

import contextlib
import ctypes
import os
import signal
import subprocess
import sys
import textwrap
import threading

import pytest

from tests import capture_cells, checkpoint_walk
from tests.capture_cells import Cell
from tools import bst_native_build_tracer as tracer
from tools import capture_owner

HUP, INT, TERM = signal.SIGHUP, signal.SIGINT, signal.SIGTERM
OWNED = (HUP, INT, TERM)


def _whole(cell):
    """What every interrupted capture owes: nothing left running, `bst` ended before the pool, status files whole."""
    assert cell.left() == {}
    assert cell.ended() == "stopped", "bst was not let stop by itself"
    assert cell.bst_ended_before_the_pool()
    assert set(cell.books()) == {"jobserver_status.json", "admission_status.json"}
    assert "Pipeline Summary" in cell.log.read_text(), "bst's closing summary was lost"
    assert cell.scratch() == []


@pytest.mark.parametrize("gap", [None, 0.0, 0.001])
def test_a_closed_terminal_ends_the_capture_with_its_books(tmp_path, gap):
    """UX-1825, UX-2432: the kernel's SIGHUP and a second 0-1 ms later, on a terminal that is already gone."""
    with Cell(tmp_path) as cell:
        master = cell.on_terminal()
        cell.built()
        os.close(master)
        if gap is not None:
            capture_cells.time.sleep(gap)
            cell.kill(HUP)
        assert cell.wait() == 128 + HUP
        _whole(cell)


def test_a_sighup_on_a_live_terminal_is_named(tmp_path):
    with Cell(tmp_path) as cell:
        cell.start()
        cell.built()
        cell.kill(HUP)
        assert cell.wait() == 128 + HUP
        assert "Interrupted (SIGHUP). Analyzing what was captured" in cell.said()
        _whole(cell)


def test_nohup_keeps_its_sighup_ignored(tmp_path):
    with Cell(tmp_path, CELL_SECONDS="1.5") as cell:
        cell.start(preexec_fn=lambda: signal.signal(HUP, signal.SIG_IGN))
        cell.built()
        cell.kill(HUP)
        assert cell.wait() == 0
        assert cell.ended() == "completed"


def test_the_second_sigterm_of_a_pair_does_not_escalate(tmp_path):
    """`timeout` signals its child and then its own group: two SIGTERMs within a millisecond are one request."""
    with Cell(tmp_path, CELL_STOP_S="1") as cell:
        cell.start()
        cell.built()
        cell.kill(TERM, TERM, gap=0.001)
        assert cell.wait() == 128 + TERM
        assert "sending SIGTERM" not in cell.said()
        _whole(cell)


@pytest.mark.parametrize("wrapper", [None, "#!/bin/sh\nbst build core.bst\n"], ids=["direct", "wrapper"])
def test_a_signal_another_thread_took_stops_a_silent_build(tmp_path, wrapper):
    """Attack 1: a stopped capture's SIGHUP goes to any thread; the main one is asleep over a `bst` that prints nothing."""
    with Cell(tmp_path, wrapper=wrapper) as cell:
        cell.start()
        cell.built()
        threads = f"/proc/{cell.proc.pid}/task"
        other = capture_cells.until(lambda: [int(tid) for tid in os.listdir(threads) if int(tid) != cell.proc.pid])[0]
        assert ctypes.CDLL(None).tgkill(cell.proc.pid, other, int(HUP)) == 0
        assert cell.wait() == 128 + HUP
        assert cell.ended() == "stopped", "the whole build ran on before the signal was seen"
        assert cell.left() == {}


def test_a_sighup_in_the_gzip_leaves_a_whole_archive(tmp_path):
    with Cell(tmp_path, mode="graceful", drive="snapshot", patch=capture_cells.SLOW_GZIP, CELL_SECONDS="0.1") as cell:
        cell.start()
        cell.built(".gzip")
        cell.kill(HUP, HUP, gap=0.001)
        assert cell.wait() == 128 + HUP
        logs = sorted(path.name for path in cell.where.rglob("plane2.log*"))
        assert logs == ["plane2.log.gz"]


@pytest.mark.parametrize("shell", ["bash", "sh"])
def test_a_wrapper_stops_at_the_build_the_signal_ended(tmp_path, shell):
    """Attack 9: a shell goes on to its next command after a child that exited 130, not after one a signal killed."""
    wrapper = f"#!/usr/bin/env {shell}\nbst build core.bst\nbst build second.bst\n"
    with Cell(tmp_path, wrapper=wrapper) as cell:
        cell.start()
        cell.built()
        cell.kill(INT)
        assert cell.wait() == 128 + INT
        assert cell.ended() == "stopped"
        assert not os.path.exists(f"{cell.mark}.second.bst"), "the wrapper went on to its next build"
        assert cell.left() == {}


def test_a_report_that_fails_after_the_signal_keeps_its_status(tmp_path):
    """Attack 10: the report's directory is gone by the time it is written."""
    with Cell(tmp_path) as cell:
        (cell.where / "gone").mkdir()
        cell.argv[cell.argv.index(str(cell.out))] = str(cell.where / "gone" / "out.json")
        cell.start()
        cell.built()
        (cell.where / "gone").rename(cell.where / "elsewhere")
        cell.kill(TERM)
        assert cell.wait() == 128 + TERM
        assert "bga: after SIGTERM: " in cell.said()
        assert cell.left() == {}


def _entry(body: str, **popen) -> subprocess.Popen:
    """`body`'s lines as the body of a process entry of its own."""
    code = "import os, signal, sys, time\nfrom tools import capture_owner as c\ndef body():\n"
    code += textwrap.indent(textwrap.dedent(body), "    ") + "\nsys.exit(c.entry(body, process=True))"
    env = {**os.environ, "PYTHONPATH": str(capture_cells.REPO)}
    env.pop("PYTHONUNBUFFERED", None)
    return subprocess.Popen([sys.executable, "-c", code], env=env, stderr=subprocess.PIPE, text=True, **popen)


@pytest.mark.parametrize("ending", ["return 0", "sys.exit(2)", "raise OSError(28, 'full')", "sys.exit('why')"])
def test_nothing_the_body_ends_in_replaces_the_first_signals_status(ending):
    """Attack 10, at `entry`: a SIGHUP recorded, then each way a body can end."""
    held = "c.current().mode = c.CUTTABLE\nos.kill(os.getpid(), signal.SIGHUP)\n"
    proc = _entry(held + ending)
    said = proc.communicate(timeout=60)[1]
    assert proc.returncode == 128 + HUP
    assert ("full" in said) == ("full" in ending) and ("why" in said) == ("why" in ending)


def test_a_signal_while_the_last_output_waits_changes_nothing(tmp_path):
    """Attack 11: SIGTERM, a report no reader takes, then a SIGINT once the body is over."""
    reader, writer = os.pipe()
    os.set_blocking(writer, False)
    with pytest.raises(BlockingIOError):
        while True:
            os.write(writer, b"p" * 4096)
    os.set_blocking(writer, True)
    over = tmp_path / "over"
    proc = _entry(
        f"""
        try:
            print("up", file=sys.stderr, flush=True)
            time.sleep(60)
        except KeyboardInterrupt:
            pass
        print("r" * 5000)
        open({str(over)!r}, "w").close()
        """,
        stdout=writer,
    )
    try:
        assert proc.stderr.readline() == "up\n"
        proc.send_signal(TERM)
        capture_cells.until(over.exists)
        capture_cells.time.sleep(0.3)  # into the flush
        assert proc.poll() is None
        proc.send_signal(INT)  # its twin by the clock: it still ends the wait
        assert "Traceback" not in proc.communicate(timeout=60)[1]
        assert proc.returncode == 128 + TERM
    finally:
        proc.kill()
        os.close(reader)
        os.close(writer)


def test_a_signal_while_the_interpreter_exits_says_nothing():
    """The status is decided: a callback the body registered runs after the owned signals are ignored."""
    proc = _entry("import atexit; atexit.register(lambda: (os.kill(os.getpid(), signal.SIGINT), time.sleep(0.01)))")
    assert proc.communicate(timeout=60)[1] == ""
    assert proc.returncode == 0


def test_a_swallowed_signal_starts_no_build():
    """A Ctrl-C a finalizer swallowed before the build counts all the same: `opened` raises at once."""
    proc = _entry(
        """
        class Finalized:
            def __del__(self):
                os.kill(os.getpid(), signal.SIGINT)
                time.sleep(0.01)
        Finalized()
        c.current().opened(print, "the build began", file=sys.stderr)
        """
    )
    said = proc.communicate(timeout=60)[1]
    assert proc.returncode == 128 + INT
    assert "the build began" not in said


@pytest.fixture
def handlers():
    before = {sig: signal.getsignal(sig) for sig in OWNED}
    yield before
    for sig, handler in before.items():
        signal.signal(sig, handler)


def test_a_library_caller_gets_its_handlers_back(handlers):
    mine = {sig: (lambda *_: None) for sig in OWNED}
    for sig, handler in mine.items():
        signal.signal(sig, handler)
    seen = []

    @tracer._owned
    def run(late):
        seen.append(capture_owner.current().live)
        if late:  # recorded, and past the capture's own last look
            capture_owner.current().mode = capture_owner.HELD
            os.kill(os.getpid(), TERM)
        return 7

    assert run(False) == 7
    with pytest.raises(tracer.CaptureInterrupted):
        run(True)
    assert seen == [True, True]
    assert {sig: signal.getsignal(sig) for sig in OWNED} == mine
    assert not capture_owner.current().live


def test_no_owner_is_found_off_the_main_thread(handlers):
    owner, found = capture_owner.Owner(), []
    owner.install()
    try:
        assert capture_owner.current() is owner
        thread = threading.Thread(target=lambda: found.append(capture_owner.current()))
        thread.start()
        thread.join()
        assert found[0] is not owner and found[0].opened(len, "ab") == 2
    finally:
        owner.leave()


@pytest.mark.skipif(
    sys.version_info < (3, 12), reason="sys.monitoring is 3.12+; the 3.12-3.14 cells run the check-point walk"
)
def test_a_signal_at_every_check_point_of_a_span_is_raised_in_it_or_recorded(handlers):
    """No check point where a signal leaves the mode open or raises past the `try` around the span."""
    state = {}

    def spans():
        owner = state["owner"] = capture_owner.Owner()
        owner.live, state["escaped"] = True, False
        signal.signal(TERM, owner._on)
        try:
            try:
                owner.opened(len, "abc")
                owner.cut(sum, range(3))
                with owner.held():
                    sum(range(3))
            except KeyboardInterrupt:
                pass
            sum(range(2))
        except KeyboardInterrupt:
            state["escaped"] = True

    def judge(_mode, _plan, raised):
        wrong = [state["escaped"] and "escaped", raised and f"raised {raised!r}"]
        wrong.append(state["owner"].mode is not capture_owner.HELD and "the mode was left open")
        return ", ".join(filter(None, wrong)) or None

    assert checkpoint_walk.walk(spans, judge, (TERM,), storms=False, modes=("main",)) == []


@pytest.mark.skipif(
    sys.version_info < (3, 12), reason="sys.monitoring is 3.12+; the 3.12-3.14 cells run the check-point walk"
)
def test_a_signal_at_every_check_point_of_an_entry_is_its_status(handlers):
    """From `install` to the last handler given back: the caller's own handler, or 128 + the signal, never a raise."""
    state = {}

    def body():
        with contextlib.suppress(KeyboardInterrupt):
            capture_owner.current().cut(sum, range(3))
        return 0

    def region():
        state["status"] = capture_owner.entry(body)

    def armed():
        state.update(mine=[], status=None)
        for sig in OWNED:
            signal.signal(sig, mine)

    def mine(signum, _frame):
        state["mine"].append(signum)

    def judge(_mode, plan, raised):
        landed, status, kept = len(state["mine"]), state["status"], signal.getsignal(TERM) is mine
        armed()
        if raised is not None or not kept:
            return f"raised {raised!r}, the caller's handler {'kept' if kept else 'lost'}"
        fits = {(1, 0), (0, 128 + TERM)} if plan.startswith("one") else {(landed, 128 + TERM), (max(landed, 1), 0)}
        return None if (landed, status) in fits else f"{landed} to the caller, status {status}"

    armed()
    assert checkpoint_walk.walk(region, judge, (TERM,), storms=False, modes=("main",)) == []


def test_a_storm_of_signals_leaves_nothing_behind(tmp_path):
    """Seeded: 1-3 of the three at random times over direct, wrapped and snapshot captures, a refused status write in
    the odd direct ones. `python3 -m tests.capture_cells 300 4` is the long one."""
    assert capture_cells.storm(tmp_path, 12, workers=3) == []
