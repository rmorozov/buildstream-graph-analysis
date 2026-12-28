"""UX-1931: a stdout or stderr whose reader, terminal or disk is gone, full or asleep never changes how a capture ends.

`capture_cells.Cell` drops PYTHONUNBUFFERED: with it, no exit flush is left to fail."""

import contextlib
import io
import itertools
import os
import pathlib
import pty
import select
import signal
import socket
import subprocess
import sys
import termios
import threading
import time
import types

import pytest

from tests import capture_cells
from tests.capture_cells import Cell
from tools import bst_run_wrapped, capture_owner, stdio_sink

HUP, INT, TERM = signal.SIGHUP, signal.SIGINT, signal.SIGTERM
REFUSED = "bga: standard output refused a write (No space left on device)"


def _pressed(cell, sig=TERM) -> int:
    """Its status once it was asked again, past the twins, until it went: each request ends one wait."""
    for _ in range(12):
        time.sleep(1.2)
        if cell.proc.poll() is not None:
            break
        cell.kill(sig)
    return cell.proc.wait(5)


def _stopped(cell):
    assert cell.left() == {}
    assert cell.ended() == "stopped"
    assert cell.bst_ended_before_the_pool()
    assert "jobserver_status.json" in cell.books()


def test_a_terminal_hung_up_with_no_signal_costs_the_build_nothing(tmp_path):
    """EIO on every write from then on: a disowned job."""
    with Cell(tmp_path, CELL_SECONDS="1") as cell:
        master, slave = pty.openpty()
        cell.start(stdout=slave, stderr=slave, start_new_session=True)
        os.close(slave)
        cell.built()
        os.close(master)
        assert cell.wait() == 0
        assert cell.ended() == "completed"


def test_a_terminal_already_hung_up_costs_the_build_nothing(tmp_path):
    """Gone before the streams are rebuilt, when `isatty` says no: its EIO is still no refusal by a file or disk."""
    gone = "import termios\nwhile True:\n    try: termios.tcgetattr(1)\n    except termios.error: break\n    time.sleep(0.01)\n"
    with Cell(tmp_path, before=gone, CELL_SECONDS="0.1") as cell:
        master, slave = pty.openpty()
        cell.start(stdout=slave, stderr=slave, start_new_session=True)
        os.close(slave)
        os.close(master)
        assert cell.wait() == 0
        assert cell.ended() == "completed"


def test_a_dead_tee_keeps_the_interrupts_status(tmp_path):
    with Cell(tmp_path) as cell:
        proc = cell.start(stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        cell.built()
        proc.stdout.close()
        cell.kill(INT)
        assert cell.wait() == 128 + INT
        _stopped(cell)


def test_a_full_disk_under_stderr_keeps_the_interrupts_status(tmp_path):
    with Cell(tmp_path) as cell, open("/dev/full", "w") as full:
        cell.start(stderr=full)
        cell.built()
        cell.kill(INT)
        assert cell.wait() == 128 + INT
        _stopped(cell)


@pytest.mark.parametrize("sig", [None, INT], ids=["clean", "interrupted"])
def test_a_refused_json_report_is_named_and_turns_only_a_zero_into_one(tmp_path, sig):
    with Cell(tmp_path, extra=("--json",), CELL_SECONDS="60" if sig else "0.1") as cell, open("/dev/full", "w") as full:
        cell.start(stdout=full)
        cell.built()
        if sig:
            cell.kill(sig)
        assert cell.wait() == (128 + sig if sig else 1)
        assert REFUSED in cell.said()


def test_a_reader_that_left_is_no_refusal(tmp_path):
    """`bga capture run --json | head`: EPIPE is the reader's choice, so the build's own 0 stays."""
    with Cell(tmp_path, extra=("--json",), CELL_SECONDS="0.1") as cell:
        cell.start(stdout=subprocess.PIPE).stdout.close()
        assert cell.wait() == 0
        assert "refused a write" not in cell.said()


@pytest.mark.parametrize("where", ["pipe", "full terminal", "filling terminal", "stopped terminal"])
def test_a_reader_that_stopped_reading_does_not_hold_the_stop(tmp_path, where):
    """Attack 4: a terminal takes a blocking write whole, however little room poll saw; Ctrl-S leaves it none. The report
    then waits for the reader, until one more signal."""
    with Cell(
        tmp_path, mode="flood" if where in ("pipe", "full terminal") else "graceful", CELL_STOP_LINES="200"
    ) as cell:
        reader, writer = os.pipe() if where == "pipe" else pty.openpty()
        cell.start(stdout=writer, stderr=writer, start_new_session=True)
        os.close(writer)
        cell.built()
        if where == "stopped terminal":
            os.write(reader, b"\x13")
        time.sleep(0.5)  # a flood has filled either by now
        cell.kill(TERM)
        capture_cells.until(cell.ended)
        # the stop read all of it with no signal to free a write
        capture_cells.until(lambda: b"Pipeline Summary" in cell.log.read_bytes())
        assert _pressed(cell) == 128 + TERM
        _stopped(cell)
        os.close(reader)


def test_a_reader_that_comes_back_after_the_stop_gets_the_report(tmp_path):
    """`bga ... 2>&1 | less`: what the stop said is lost past `STALL_S`, the report is not."""
    with Cell(tmp_path, mode="flood", CELL_STOP_LINES="200") as cell:
        proc = cell.start(stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        cell.built()
        time.sleep(0.5)
        cell.kill(INT)
        capture_cells.until(lambda: cell.ended())
        time.sleep(3)  # past the stop's own limit
        assert proc.poll() is None
        out = proc.stdout.read()
        assert cell.wait() == 128 + INT
        assert b"Wrapped command exit code: 130" in out
        _stopped(cell)


def _fill(writer) -> None:
    os.set_blocking(writer, False)
    with contextlib.suppress(BlockingIOError):
        while True:
            os.write(writer, b"z" * 512)
    os.set_blocking(writer, True)  # one description: the capture's end too


def _paused_in_the_report(cell) -> int:
    """The build is over, and the reader of both streams sleeps as the report comes; its end of the pipe."""
    reader, writer = os.pipe()
    cell.start(stdout=writer, stderr=writer)
    got = b""
    while b"Return code: 0" not in got:
        assert (data := os.read(reader, 65536)), got
        got += data
    _fill(writer)
    os.close(writer)
    capture_cells.until(lambda: cell.out.exists())
    time.sleep(1)  # into the write
    return reader


@pytest.mark.parametrize("sig", [INT, HUP])
@pytest.mark.parametrize("back", [1, 3])
def test_the_first_signal_after_the_build_leaves_the_reader_two_seconds(tmp_path, sig, back):
    """Nothing is left to stop: a reader back in time gets the report, a later one the line that says it is lost."""
    with Cell(tmp_path, patch=capture_cells.SLOW_REPORT, CELL_SECONDS="0.1") as cell:
        reader = _paused_in_the_report(cell)
        cell.kill(sig)
        time.sleep(back)
        got = b""
        while data := os.read(reader, 65536):
            got += data
        os.close(reader)
        assert cell.wait() == 128 + sig
        said = got.replace(b"z" * 512, b"")
        assert (b"Wrapped command exit code: 0" in said) == (back == 1)
        assert (b"bga: standard output refused a write (its reader stopped reading)" in said) == (back == 3)


#: A report past stdout's buffer; `mark`.cut is there once an interrupt raised in the write and the sink decided on it.
CUT_REPORT = """
from tools import stdio_sink
write_, slow_ = stdio_sink.Quiet._write, t._dump_report
def told(self, view):
    try:
        return write_(self, view)
    except KeyboardInterrupt:
        open(mark + ".cut", "w").close()
        raise
stdio_sink.Quiet._write = told
t._dump_report = lambda *args: (slow_(*args), print("r" * 300_000))
"""

#: The interrupt comes with room in the pipe: after the poll that found it, at the report's third chunk.
CTRL_C_WITH_ROOM = """
import signal, types
chunks = []
def write(fd, data):
    if bytes(data[:2]) == b"rr":
        chunks.append(fd)
        if len(chunks) == 3:
            signal.raise_signal(signal.SIGINT)
    return os.write(fd, data)
stdio_sink.os = types.SimpleNamespace(**{**vars(os), "write": write})
"""


def _read_out(reader) -> bytes:
    got = b""
    while data := os.read(reader, 65536):
        got += data
    os.close(reader)
    return got


def test_a_ctrl_c_that_cuts_a_stuck_report_still_says_so(tmp_path):
    """A report past stdout's buffer is written as it is made, where a Ctrl-C raises: stderr is not muted with it."""
    with Cell(tmp_path, patch=capture_cells.SLOW_REPORT + CUT_REPORT, CELL_SECONDS="0.1") as cell:
        reader = _paused_in_the_report(cell)
        cell.kill(INT)
        cell.built(".cut")
        got = _read_out(reader)
        assert cell.wait() == 128 + INT
        assert b"refused a write (its reader stopped reading)" in got


def test_a_ctrl_c_that_cuts_a_report_being_read_says_so(tmp_path):
    """UX-2751: the reader is back before the interrupt lands, and the rest of the report is as lost."""
    with Cell(tmp_path, patch=CUT_REPORT + CTRL_C_WITH_ROOM, CELL_SECONDS="0.1") as cell:
        reader, writer = os.pipe()
        cell.start(stdout=writer, stderr=writer)
        os.close(writer)
        got = _read_out(reader)
        assert cell.wait() == 128 + INT
        assert got.count(b"r" * 4096) == 2, "cut at its third chunk"
        assert b"an interrupt came in a write: standard output may lack part" in got


@pytest.mark.parametrize("room", [False, True], ids=["stuck", "read meanwhile"])
def test_an_interrupt_between_two_polls_of_a_stuck_pipe_names_the_reader(monkeypatch, room):
    """UX-3330: raised where the loop reads the clock, past its poll; the stream is mute then, unless there is room again."""
    reader, writer, _ = _full_pipe()
    quiet = stdio_sink.Quiet(writer)

    def clock():
        if room:
            os.read(reader, 65536)
        raise KeyboardInterrupt

    monkeypatch.setattr(stdio_sink, "time", types.SimpleNamespace(monotonic=clock, sleep=time.sleep))
    with pytest.raises(KeyboardInterrupt):
        quiet.write(b"r" * 9000)
    assert (quiet.cut, quiet._muted(), quiet.interrupted) == (not room, not room, True)
    quiet.release()
    os.close(writer)
    os.close(reader)


def _cut_at(monkeypatch, nth: int) -> list:
    """`stdio_sink`'s `nth` write raises before it sends anything; what the others sent."""
    sent, calls = [], []

    def write(_fd, data):
        calls.append(data)
        if len(calls) == nth:
            raise KeyboardInterrupt
        sent.append(bytes(data))
        return len(data)

    monkeypatch.setattr(stdio_sink, "os", types.SimpleNamespace(**{**vars(os), "write": write}))
    return sent


@pytest.fixture
def printed():
    """A buffered stream over a `Quiet`; pytest sets its own stdout after a fixture, so the test puts this one there."""
    reader, writer = os.pipe()
    quiet = stdio_sink.Quiet(writer)
    stream = io.TextIOWrapper(io.BufferedWriter(quiet, 8192), encoding="utf-8")
    yield stream
    stream.flush()
    quiet.release()
    os.close(writer)
    os.close(reader)


@pytest.mark.parametrize(
    "parts",
    [["one line\n", "r" * 20_000], ["r" * 20_000, "r" * 20_000], ["short\n"], ["r" * 20_000]],
    ids=["a line kept, a report", "the same start again", "kept whole", "a report"],
)
def test_a_write_an_interrupt_left_is_said_whatever_its_buffer_kept(monkeypatch, printed, parts):
    """UX-2751: a buffer keeps its older bytes and drops those in hand, so no later write tells what was lost."""
    monkeypatch.setattr(sys, "stdout", printed)
    sent = _cut_at(monkeypatch, 1)
    raised = 0
    for part in parts:
        try:
            printed.write(part)
            printed.flush()
        except KeyboardInterrupt:
            raised += 1
    assert raised == 1
    assert stdio_sink.lost() == stdio_sink.INTERRUPTED, len(b"".join(sent))


def test_only_a_write_an_interrupt_left_is_said(monkeypatch, printed):
    """Not a finished one, one refused for its argument, or one another thread is in; the interrupt is beside the send."""
    monkeypatch.setattr(sys, "stdout", printed)
    print("whole", flush=True)
    with pytest.raises(TypeError):
        printed.buffer.raw.write("text")
    sending, over = threading.Event(), threading.Event()
    with monkeypatch.context() as patch:
        patch.setattr(stdio_sink.Quiet, "_write", lambda self, view: (sending.set(), over.wait(60)))
        thread = threading.Thread(target=printed.buffer.raw.write, args=(b"x",))
        thread.start()
        sending.wait(60)
        assert stdio_sink.lost() is None
        over.set()
        thread.join()
    with monkeypatch.context() as patch:
        patch.setattr(stdio_sink.Quiet, "_muted", lambda self: signal.raise_signal(signal.SIGINT))
        with pytest.raises(KeyboardInterrupt):
            print("r" * 20_000)
    assert stdio_sink.lost() == stdio_sink.INTERRUPTED


@pytest.mark.parametrize("log", [True, False], ids=["wrapper", "no log"])
def test_a_stopped_build_leaves_its_report_a_minute(tmp_path, log):
    """The one signal came while a build ran, under a wrapper or with no log of it: its report waits past `STALL_S`."""
    slow = capture_cells.SLOW_REPORT.replace("0.5", "1.5")
    with Cell(tmp_path, wrapper="#!/bin/sh\nbst build core.bst\n" if log else None, patch=slow, log=log) as cell:
        reader, writer = os.pipe()
        cell.start(stdout=writer, stderr=writer)
        cell.built()
        cell.kill(INT)
        capture_cells.until(cell.ended)
        time.sleep(0.7)
        _fill(writer)
        os.close(writer)
        time.sleep(5)
        got = b""
        while data := os.read(reader, 65536):
            got += data
        os.close(reader)
        assert cell.wait() == 128 + INT and b"Wrapped command exit code: 130" in got


@pytest.mark.parametrize("stopped,sig", [(False, INT), (False, HUP), (True, INT)])
@pytest.mark.parametrize("wrapper", [None, "#!/bin/sh\nbst build core.bst\n"], ids=["direct", "wrapper"])
def test_a_signal_no_write_was_waiting_at_hurries_every_later_one(tmp_path, stopped, sig, wrapper):
    """It comes as the report is computed, `stopped` a second one after the build's, and nobody reads either pipe."""
    slow = capture_cells.SLOW_REPORT.replace("0.5", "4")
    with Cell(tmp_path, wrapper=wrapper, patch=slow, CELL_SECONDS="60" if stopped else "0.1") as cell:
        (out, out_w), (err, err_w) = os.pipe(), os.pipe()
        cell.start(stdout=out_w, stderr=err_w)
        cell.built()
        if stopped:
            cell.kill(INT)
        capture_cells.until(cell.ended)
        time.sleep(1.5)  # the build's end is read, and the next signal a press of its own
        for end in (out_w, err_w):
            _fill(end)
            os.close(end)
        cell.kill(sig)
        assert cell.proc.wait(25) == 128 + sig  # not `REPORT_S` for each pipe
        os.close(out)
        os.close(err)


@pytest.mark.parametrize("sig", [INT, HUP])
def test_one_signal_after_the_build_ends_a_capture_nobody_reads(tmp_path, sig):
    """Each stream gets its two seconds, not `REPORT_S`: a `timeout -k 10` would send its SIGKILL first."""
    with Cell(tmp_path, patch=capture_cells.SLOW_REPORT, CELL_SECONDS="0.1") as cell:
        reader = _paused_in_the_report(cell)
        cell.kill(sig)
        assert cell.proc.wait(20) == 128 + sig
        os.close(reader)


def test_the_second_press_after_the_build_ends_the_wait_at_once(tmp_path):
    with Cell(tmp_path, patch=capture_cells.SLOW_REPORT, CELL_SECONDS="0.1") as cell:
        reader = _paused_in_the_report(cell)
        cell.kill(INT, INT, gap=1.2)
        assert cell.proc.wait(20) == 128 + INT  # well inside `REPORT_S`
        os.close(reader)


def _fifo(cell):
    cell.log.unlink(missing_ok=True)
    os.mkfifo(cell.log)
    return os.open(cell.log, os.O_RDONLY | os.O_NONBLOCK)


@pytest.mark.parametrize("read", [False, True], ids=["nobody reads", "read late"])
def test_a_wrapped_log_nobody_reads_does_not_hold_the_stop(tmp_path, read):
    """`--wrapped-log` on a FIFO that is full: the first Ctrl-C stops the build, the next ends the wait for a reader."""
    with Cell(tmp_path, mode="flood") as cell:
        fifo = _fifo(cell)
        cell.start()
        cell.built()
        time.sleep(0.5)
        cell.kill(INT)
        capture_cells.until(lambda: "for a reader of the build's log" in cell.said())
        assert cell.ended() == "stopped"
        got = b""
        if read:
            while select.select([fifo], [], [], 30)[0] and (data := os.read(fifo, 65536)):
                got += data
            cell.wait()
        else:
            _pressed(cell, INT)
        os.close(fifo)
        cell.log.unlink()  # a FIFO would hold `_stopped`'s reads
        assert cell.wait() == 128 + INT
        _stopped(cell)
        assert ("nobody read the build's log" in cell.said()) == (not read)
        lines = got.splitlines()
        assert not read or (b"Pipeline Summary" in lines[-1] and all(line.startswith(b"[wrapper][") for line in lines))


def _log_on_a_terminal(cell) -> tuple:
    master, slave = os.openpty()
    cell.log.unlink(missing_ok=True)
    cell.log.symlink_to(os.ttyname(slave))
    return master, slave


@pytest.mark.parametrize("sig", [INT, TERM])
@pytest.mark.parametrize("shared", [False, True], ids=["log alone", "stderr too"])
def test_a_wrapped_log_on_a_terminal_nobody_reads_does_not_hold_the_stop(tmp_path, sig, shared):
    """A terminal takes a blocking write whole, so the flood's last line, which does not fit, held the capture deaf."""
    with Cell(tmp_path, mode="flood") as cell:
        master, slave = _log_on_a_terminal(cell)
        cell.start(stderr=slave if shared else None)
        cell.built()
        time.sleep(0.5)
        cell.kill(sig)
        capture_cells.until(cell.ended, 20)
        assert cell.ended() == "stopped"
        time.sleep(3)  # past `STALL_S`: what is left waits for a reader
        assert _pressed(cell, INT) == 128 + sig
        cell.log.unlink()
        _stopped(cell)
        os.close(slave)
        os.close(master)


def test_a_log_stopped_by_ctrl_s_after_the_poll_keeps_no_signal_out(tmp_path):
    """The poll finds room, then Ctrl-S: the write returns, and one signal ends the wait. After Ctrl-Q all of it comes."""
    master, slave = os.openpty()
    owner = capture_owner.Owner()
    ready = types.SimpleNamespace(poll=lambda _wait: [(slave, select.POLLOUT)])  # as one byte of room reads, too

    def ends(call, *args) -> bool:
        thread = threading.Thread(target=call, args=args, daemon=True)
        thread.start()
        thread.join(5)
        return not thread.is_alive()

    with open(os.ttyname(slave), "w") as out:
        log, late = bst_run_wrapped._Log(out, owner), bst_run_wrapped._Log(out, owner)
        real, log.room, late.room = log.room, ready, ready
        termios.tcflow(slave, termios.TCOOFF)
        try:
            told = ends(log.told, "a line of the stop") and ends(late.told, "never read")
            threading.Timer(0.5, setattr, (owner, "presses", 1)).start()
            settled = told and ends(late.settle)
        finally:
            termios.tcflow(slave, termios.TCOON)
        assert told and log.fault is None and b"a line of the stop" in log.owed
        assert settled and "nobody read the build's log" in str(late.fault)
        log.room = real
        log.settle()
        assert log.owed == b"" and b"INFO: a line of the stop" in os.read(master, 4096)
    os.close(slave)
    os.close(master)


def _full_pipe() -> tuple:
    """Its write end takes nothing more, and a poll that says otherwise: a second writer took the room in between."""
    reader, writer = os.pipe()
    _fill(writer)
    ready = types.SimpleNamespace(poll=lambda _wait: [(writer, select.POLLOUT)], register=lambda *_: None)
    return reader, writer, ready


def test_a_second_writer_on_the_streams_pipe_keeps_no_signal_out(monkeypatch):
    """The poll finds room and another process takes it: a signal still ends the wait, and the pipe's flags stay."""
    reader, writer, ready = _full_pipe()
    owner = capture_owner.Owner()
    owner.stopping = True
    monkeypatch.setattr(stdio_sink.select, "poll", lambda: ready)
    quiet = stdio_sink.Quiet(writer, owner)
    thread = threading.Thread(target=quiet.write, args=(b"a line",), daemon=True)
    thread.start()
    time.sleep(0.3)
    owner.presses = 1
    thread.join(5)
    held = thread.is_alive()
    os.read(reader, 65536)  # lets a blocked write go
    thread.join(5)
    assert not held and quiet.cut and os.get_blocking(writer)
    quiet.release()
    os.close(writer)
    os.close(reader)


def test_a_second_writer_on_the_logs_fifo_keeps_no_signal_out():
    reader, writer, ready = _full_pipe()
    owner = capture_owner.Owner()
    with open(writer, "w") as out:
        log = bst_run_wrapped._Log(out, owner)
        log.room = ready
        thread = threading.Thread(target=lambda: (log.told("a line"), log.settle()), daemon=True)
        thread.start()
        time.sleep(0.3)
        owner.presses = 1
        thread.join(5)
        held = thread.is_alive()
        os.read(reader, 65536)
        thread.join(5)
        assert not held and "nobody read the build's log" in str(log.fault) and os.get_blocking(writer)
    os.close(reader)


def test_a_pty_master_is_written_as_it_is():
    """Opened again it is a new pty, and the lines went there."""
    master, slave = os.openpty()
    assert stdio_sink.own_description(master) == master
    os.close(slave)
    os.close(master)


def _stalled(proc, seconds: float) -> None:
    """Stop `proc` for `seconds`, and return once it is stopped: of signals queued together the lower number is taken first."""
    proc.send_signal(signal.SIGSTOP)
    stat = pathlib.Path(f"/proc/{proc.pid}/stat")
    capture_cells.until(lambda: stat.read_text().rpartition(")")[2].split()[0] == "T")
    threading.Timer(seconds, proc.send_signal, [signal.SIGCONT]).start()


@pytest.mark.parametrize("late", [0, 0.6])
def test_a_press_during_a_stops_log_write_escalates_the_stop(tmp_path, late):
    """The log is full, `bst` ignores SIGINT: the second Ctrl-C still brings the SIGTERM. Also when the host runs the
    capture `late` s after the first."""
    with Cell(tmp_path, mode="slow", CELL_STOP_LINES="400") as cell:
        fifo = _fifo(cell)
        filler = os.open(cell.log, os.O_WRONLY | os.O_NONBLOCK)
        cell.start()
        cell.built()
        time.sleep(0.5)  # its first line is in the log
        os.write(filler, b"x" * 65000)
        if late:
            _stalled(cell.proc, late)
        cell.kill(INT)
        capture_cells.until(
            lambda: "for the build to stop" in cell.said()
        )  # it counted the first, whichever thread took it
        time.sleep(1.1)
        cell.kill(INT)
        capture_cells.until(lambda: "for a reader of the build's log" in cell.said())
        assert cell.ended() == "stopped", cell.said()
        assert _pressed(cell, INT) == 128 + INT
        os.close(fifo)
        os.close(filler)
        cell.log.unlink()
        _stopped(cell)


def test_the_cells_second_press_waits_until_the_first_was_taken(tmp_path):
    """A capture the host stalled for 0.6 s still gets two presses over 1 s apart."""
    script = (
        "import os, signal, time\nsignal.signal(2, lambda *_: os.write(1, f'{time.time()}\\n'.encode()))\n"
        "os.write(1, b'up\\n')\n"  # `print` refuses a second call inside its own
    )
    script += "while True:\n    time.sleep(0.01)\n"
    with subprocess.Popen([sys.executable, "-c", script], stdout=subprocess.PIPE, text=True) as proc:
        try:
            assert proc.stdout.readline() == "up\n"
            _stalled(proc, 0.6)
            cell = types.SimpleNamespace(proc=proc)
            cell._taken = types.MethodType(Cell._taken, cell)
            Cell.kill(cell, INT, INT, gap=1.2)
            first, second = (float(proc.stdout.readline()) for _ in range(2))
        finally:
            proc.kill()
    assert second - first > 1.2


@pytest.mark.parametrize("sig,elsewhere", [(INT, False), (HUP, True)], ids=["main thread", "another thread"])
def test_a_log_whose_reader_never_came_starts_no_build(tmp_path, sig, elsewhere):
    """Opening a FIFO waits for the other end: a signal ends that too, whichever thread took it."""
    with Cell(tmp_path, patch=capture_cells.OPEN_THREAD) as cell:
        os.close(_fifo(cell))
        cell.start()
        capture_cells.until(lambda: "bga head:" in cell.said() or cell.where.joinpath("proj/.bga/tmp").exists())
        time.sleep(1)
        if elsewhere:
            cell.kill_another_thread(sig)
        else:
            cell.kill(sig)
        assert cell.wait() == 128 + sig
        cell.log.unlink()
        assert not cell.mark.exists() and cell.left() == {}


def test_a_log_whose_reader_comes_late_gets_the_whole_build(tmp_path):
    with Cell(tmp_path, CELL_SECONDS="0.5") as cell:
        os.close(_fifo(cell))
        cell.start()
        capture_cells.until(lambda: "bga head:" in cell.said() or cell.where.joinpath("proj/.bga/tmp").exists())
        time.sleep(1)
        assert not cell.mark.exists(), "the build began with nobody to read its log"
        got = cell.log.read_bytes()
        assert cell.wait() == 0 and cell.ended() == "completed"
        assert b"Executing command:" in got.splitlines()[0] and b"Return code: 0" in got.splitlines()[-1]


def test_a_log_on_a_socket_is_refused_and_not_waited_for(tmp_path):
    with socket.socket(socket.AF_UNIX) as listener:
        listener.bind(str(tmp_path / "log"))
        with pytest.raises(OSError, match="No such device or address"):
            bst_run_wrapped.open_log(str(tmp_path / "log"), capture_owner.Owner())


@pytest.mark.parametrize("how", ["env", "-u", "buffered"])
def test_an_unbuffered_python_still_shows_a_line_at_once(how):
    """Attack 5: `python -u` and PYTHONUNBUFFERED=1 write stdout through; the stream that replaces it must too."""
    body = "import sys\nfrom tools import capture_owner as c\n"
    body += "sys.exit(c.entry(lambda: print('out') or sys.stdin.read() and 0, process=True))"
    env = {**os.environ, "PYTHONPATH": str(capture_cells.REPO)}
    env.pop("PYTHONUNBUFFERED", None)
    if how == "env":
        env["PYTHONUNBUFFERED"] = "1"
    argv = [sys.executable, *(["-u"] if how == "-u" else []), "-c", body]
    proc = subprocess.Popen(argv, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        ready = bool(select.select([proc.stdout], [], [], 1 if how == "buffered" else 60)[0])
        assert ready == (how != "buffered")  # the last arm: a buffered pipe is still buffered, as on any Python
        assert proc.communicate(b"", timeout=60)[0] == b"out\n"
        assert proc.returncode == 0
    finally:
        proc.kill()


def test_a_live_reader_that_pauses_after_the_stop_gets_every_byte():
    """Attack 12: SIGINT, a 300,000-byte report, a reader that starts past `STALL_S`: nothing is being stopped by then."""
    body = """
import os, signal, sys, time
from tools import capture_owner as c, stdio_sink
stdio_sink.STALL_S = 0.3
def body():
    try:
        c.current().building = True
        os.kill(os.getpid(), signal.SIGINT); time.sleep(60)
    except KeyboardInterrupt:
        c.current().building = False
        print("up", file=sys.stderr, flush=True)
    for _ in range(3000):
        print("r" * 99)
sys.exit(c.entry(body, process=True))"""
    env = {**os.environ, "PYTHONPATH": str(capture_cells.REPO)}
    env.pop("PYTHONUNBUFFERED", None)
    proc = subprocess.Popen(
        [sys.executable, "-c", body], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    )
    assert proc.stderr.readline() == "up\n"
    time.sleep(1.5)
    out, err = proc.communicate(timeout=60)
    assert (len(out), proc.returncode) == (300_000, 128 + INT)
    assert err == "bga: SIGINT came once the work was over (exit 0); exiting 130.\n"


def test_eagain_is_waited_out():
    """A description another program made non-blocking: full is not refused."""
    reader, writer = os.pipe()
    os.set_blocking(writer, False)
    quiet = stdio_sink.Quiet(writer)
    got = []

    def read():
        time.sleep(0.3)
        while data := os.read(reader, 65536):
            got.append(data)

    thread = threading.Thread(target=read)
    thread.start()
    assert quiet.write(b"x" * 300_000) == 300_000
    quiet.release()  # its own description holds the pipe open too
    os.close(writer)
    thread.join()
    os.close(reader)
    assert quiet.refused is None and len(b"".join(got)) == 300_000


def test_a_signal_during_a_stuck_write_ends_it(monkeypatch):
    """Held, with nothing being stopped: without this, no Ctrl-C would end a write to a reader that sleeps."""
    monkeypatch.setattr(stdio_sink, "REPORT_S", 0.5)
    reader, writer = os.pipe()
    owner = types.SimpleNamespace(
        stopping=False, building=True, first=None, presses=0, stops=0, hurried=False, stalled={}, ending=lambda: False
    )
    info = os.fstat(writer)
    owner.owed = ((info.st_dev, info.st_ino),)
    quiet, beside = stdio_sink.Quiet(writer, owner), stdio_sink.Quiet(writer, owner)
    threading.Timer(0.5, lambda: owner.__dict__.update(first=INT, presses=1)).start()
    began = time.monotonic()
    quiet.write(b"x" * 300_000)
    assert quiet.cut and time.monotonic() - began >= 0.5
    assert beside.write(b"y") == 1 and beside.cut, "the same file, so the same reader"
    owner.stops = 1  # the stop is over: a reader is waited for again, and then given up
    quiet.cut, began = False, time.monotonic()
    quiet.write(b"x")
    assert quiet.cut and time.monotonic() - began >= 0.5
    owner.stops, quiet.cut = 2, False
    assert os.read(reader, 65536) and quiet.write(b"x") == 1 and quiet.cut, "given up for good"
    os.close(reader)
    os.close(writer)


def test_the_streams_go_back_after_a_system_exit():
    """`main()` left by argparse's own exit: the caller's stdout is its own again; on a full disk that exit is no 0."""
    body = "import sys\nfrom tools import bga_doctor\nmine, sys.argv = sys.stdout, ['bga doctor', '--help']\n"
    body += "try:\n    bga_doctor.main()\nfinally:\n    print('mine' if sys.stdout is mine else 'not', file=sys.stderr)"
    env = {**os.environ, "PYTHONPATH": str(capture_cells.REPO)}
    env.pop("PYTHONUNBUFFERED", None)
    run = [sys.executable, "-c", body]
    clean = subprocess.run(run, env=env, capture_output=True, text=True, timeout=60)
    assert (clean.returncode, clean.stderr) == (0, "mine\n") and "usage:" in clean.stdout
    with open("/dev/full", "w") as full:
        refused = subprocess.run(run, env=env, stdout=full, stderr=subprocess.PIPE, text=True, timeout=60)
    assert refused.returncode == 1
    assert REFUSED in refused.stderr and "Exception ignored" not in refused.stderr


@pytest.mark.parametrize("tool", ["bga_doctor", "bst_run_wrapped"])
def test_the_tool_still_runs_as_a_file(tool):
    env = {**os.environ, "PYTHONPATH": str(capture_cells.REPO)}
    argv = [sys.executable, str(capture_cells.REPO / "tools" / f"{tool}.py"), "--help"]
    done = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=60)
    assert done.returncode == 0 and "usage:" in done.stdout, done.stderr


def test_a_full_log_does_not_cancel_the_stop(tmp_path):
    """Attack 3, under a signal: the stop runs to its end, the status stays, and stderr names the refused log."""
    with Cell(tmp_path, patch=capture_cells.FULL_LOG) as cell:
        cell.start()
        cell.built()
        cell.kill(INT)
        assert cell.wait() == 128 + INT
        _stopped(cell)
        assert "Pipeline Summary" in cell.said()
        assert "No space left on device (errno 28)" in cell.said()


def test_a_full_log_ends_an_unsignalled_capture_and_its_build(tmp_path):
    """Attack 3, no signal: an error and not a 0, and the sweep runs for an exception as for a signal."""
    with Cell(tmp_path, mode="flood", patch=capture_cells.FULL_LOG) as cell:
        cell.start()
        assert cell.wait() == 1
        assert "No space left on device" in cell.said()
        _stopped(cell)


def test_a_library_run_wrapped_stops_its_build_when_the_log_fills(tmp_path, monkeypatch):
    """The same with no owner, and the first refusal is what is raised."""

    class Full:
        lines = 0

        def write(self, _text):
            Full.lines += 1
            if Full.lines > 4:
                raise OSError(28, "No space left on device", f"line {Full.lines}")

        def flush(self):
            pass

    with Cell(tmp_path, mode="flood") as cell:
        monkeypatch.chdir(cell.project)
        with pytest.raises(OSError, match="line 5"):
            bst_run_wrapped.run_wrapped(str(cell.project), ["bst", "build", "core.bst"], Full(), env=cell.env)
        assert cell.ended() == "stopped"
        assert cell.left() == {}


def test_each_line_is_logged_as_it_comes_and_none_is_lost(tmp_path):
    """The read loop polls: a line is out before the next one is written, a line in two halves is one, a last one with no
    newline and one a grandchild writes after `bst` left still count."""
    bst = tmp_path / "bst"
    bst.write_text(
        f"#!{sys.executable}\n"
        "import os, subprocess, sys, time\n"
        "print('one', flush=True)\n"
        "end = time.monotonic() + 30\n"
        f"while not os.path.exists({str(tmp_path / 'seen')!r}):\n"
        "    if time.monotonic() > end: sys.exit('the first line was held back')\n"
        "    time.sleep(0.01)\n"
        "os.write(1, b'tw'); time.sleep(0.4); os.write(1, b'o\\r\\n' + b''.join(b'%d\\n' % i for i in range(5000)))\n"
        "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(1); print(\"late\", end=\"\")'])\n"
    )
    bst.chmod(0o755)
    lines = []

    class Log:
        def write(self, text):
            lines.append(text.partition("INFO: ")[2])
            if lines[-1] == "one\n":
                (tmp_path / "seen").touch()  # `bst` waits for this

        def flush(self):
            pass

    assert bst_run_wrapped.run_wrapped(str(tmp_path), [str(bst), "build", "x.bst"], Log()) == 0
    want = ["one\n", "two\n", *(f"{i}\n" for i in range(5000)), "late\n"]
    pairs = itertools.zip_longest(lines[lines.index("one\n") : -2], want)
    assert next((pair for pair in pairs if pair[0] != pair[1]), None) is None  # a diff of 5000 lines takes minutes
