"""UX-3772: a samples file or a refusal that nobody reads costs a capture `STALL_S` at most, and what was cut is named."""

import errno
import fcntl
import json
import os
import signal
import socket
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from bga import refusal
from tests.capture_cells import Cell, until
from tools import bst_native_build_tracer as tracer
from tools import capture_owner, stdio_sink

REPO = Path(__file__).resolve().parents[2]
F_SETPIPE_SZ = 1031


class _Series(tracer._Samples):
    def __init__(self, path):
        super().__init__()
        self.path = str(path)


@pytest.fixture
def fifo(tmp_path, monkeypatch):
    monkeypatch.setattr(stdio_sink, "STALL_S", 0.4)
    os.mkfifo(tmp_path / "f")
    return tmp_path / "f"


def _read(path) -> int:
    """A reader's end, with room for one page."""
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    fcntl.fcntl(fd, F_SETPIPE_SZ, 4096)
    return fd


def test_a_fifo_nobody_opens_is_refused(fifo):
    series, start = _Series(fifo), time.monotonic()
    assert not series.claim() and not series._write({"t": 1})
    assert 0.4 <= time.monotonic() - start < 2
    assert isinstance(series.refused, tracer.NotOurs) and "nothing reads it" in str(series.refused)


def test_a_signal_ends_the_wait_for_a_reader(fifo, monkeypatch):
    monkeypatch.setattr(stdio_sink, "STALL_S", 30)
    owner = capture_owner.Owner()
    monkeypatch.setattr(capture_owner, "current", lambda: owner)
    threading.Timer(0.2, owner.seen.append, [signal.SIGINT]).start()
    start = time.monotonic()
    assert not _Series(fifo).claim() and time.monotonic() - start < 5


def test_two_series_wait_together(fifo):
    one, two, start = _Series(fifo), _Series(fifo), time.monotonic()
    two.waits = one.waits
    assert not one.claim() and not two.claim() and time.monotonic() - start < 0.7


def test_the_second_has_all_of_its_wait_when_the_first_found_its_reader(fifo):
    one, two = _Series(fifo), _Series(str(fifo) + "2")
    os.mkfifo(two.path)
    two.waits = one.waits
    ends = []
    for after, path in ((0.3, one.path), (0.6, two.path)):
        threading.Timer(after, lambda path=path: ends.append(_read(path))).start()
    assert one.claim() and two.claim()
    until(lambda: len(ends) == 2)
    for end in ends:
        os.close(end)


def test_the_two_series_of_a_capture_share_their_wait(tmp_path):
    see = """
reached = t._Samples._reached
def seen(self):
    print("waits in", id(self.waits), file=sys.stderr)
    return reached(self)
t._Samples._reached = seen
"""
    extra = []
    for flag in ("--cpu-samples", "--host-samples"):
        os.mkfifo(tmp_path / flag)
        extra += [flag, str(tmp_path / flag)]
    with Cell(tmp_path, extra=extra, patch=see, CELL_SECONDS="1") as cell:
        cell.start()
        assert cell.wait() == 1
        lists = [line for line in cell.said().splitlines() if line.startswith("waits in")]
        assert len(lists) == 2 and len(set(lists)) == 1, lists


def test_what_is_no_fifo_is_not_waited_for(fifo, monkeypatch):
    """A socket's open says ENXIO too."""
    monkeypatch.setattr(stdio_sink, "STALL_S", 30)
    with socket.socket(socket.AF_UNIX) as there:
        there.bind(str(fifo) + ".s")
        series, start = _Series(str(fifo) + ".s"), time.monotonic()
        assert not series.claim() and time.monotonic() - start < 5 and series.refused.errno == errno.ENXIO


def test_a_reader_that_comes_late_gets_every_row(fifo):
    got = []
    late = threading.Timer(0.2, lambda: got.append(fifo.read_text()))
    late.start()
    series = _Series(fifo)
    assert series.claim() and series._write({"t": 1})
    series._close()
    late.join(5)
    assert got == ['{"t":1}\n']


def test_a_reader_that_stopped_costs_one_wait(fifo):
    end, series = _read(fifo), _Series(fifo)
    assert series.claim()
    start = time.monotonic()
    wrote = [series._write({"t": n, "of": "x" * 200}) for n in range(100)]
    assert 0.4 <= time.monotonic() - start < 2
    assert wrote[0] and not any(wrote[wrote.index(False) :])
    assert series.refused.errno == errno.EAGAIN and "took nothing for" in str(series.refused)
    series._close()
    rows = os.read(end, 65_536).decode()
    os.close(end)
    assert rows.endswith("\n") and [json.loads(row)["t"] for row in rows.splitlines()] == list(
        range(wrote.index(False))
    )


def test_a_reader_that_lags_loses_nothing(fifo):
    """A live `gzip` met a full pipe 12 times in 10 ticks, for 4.7 ms at most."""
    end, series, got = _read(fifo), _Series(fifo), []
    os.set_blocking(end, True)

    def slowly():
        while piece := os.read(end, 4096):
            got.append(piece)
            time.sleep(0.05)

    reader = threading.Thread(target=slowly)
    assert series.claim()
    reader.start()
    assert all(series._write({"t": n, "of": "x" * 200}) for n in range(300))  # 65 kB at 4 kB in 50 ms: over STALL_S
    series._close()
    reader.join(10)
    os.close(end)
    assert [json.loads(row)["t"] for row in b"".join(got).splitlines()] == list(range(300))


def test_a_write_after_the_close_reaches_no_other_file(fifo, tmp_path):
    end, series = _read(fifo), _Series(fifo)
    assert series.claim()
    number = series._own
    series._close()
    with open(tmp_path / "other", "w") as other:  # it takes the lowest free number
        assert other.fileno() == number and not series._write({"t": 1})
    os.close(end)
    assert (tmp_path / "other").read_text() == ""


@pytest.mark.parametrize("flag", ["--cpu-samples", "--host-samples"])
def test_the_capture_goes_on_and_names_it(tmp_path, flag):
    os.mkfifo(tmp_path / "f")
    with Cell(tmp_path, extra=(flag, str(tmp_path / "f")), CELL_SECONDS="1") as cell:
        cell.start()
        assert cell.wait() == 1
        assert f"a record of this capture was lost: {tmp_path}/f: " in cell.said() and "nothing reads it" in cell.said()
        assert "The build finished (0)" in cell.said()


@pytest.mark.parametrize("encoding", ["utf-8", "utf-16", "utf-32"])
@pytest.mark.parametrize(
    "said", ["short", "x" * 9_999, "\N{GRINNING FACE}" * 9_999], ids=["short", "one byte each", "four bytes each"]
)
def test_a_refusal_is_measured_in_the_bytes_it_takes(encoding, said):
    text = refusal._fitting("general_error", said, 1, encoding)
    assert len(text.encode(encoding)) <= refusal.WHOLE and json.loads(text)["exit_code"] == 1


@pytest.mark.parametrize("encoding, room", [("utf-8", 100), ("utf-16", 4096)])
def test_a_refusal_waits_for_no_reader(encoding, room):
    """`poll` says a pipe has room; another writer, or a page that is half full, takes it before the write."""
    reader, writer = os.pipe()
    fcntl.fcntl(writer, F_SETPIPE_SZ, 8192)
    os.write(writer, b"#" * (8192 - room))
    code = """
import sys
from bga import refusal
refusal._has_room = lambda out: True
refusal._print(2, refusal._Watched(sys.stdout), ["Error: " + "why " * 900])
"""
    env = {**os.environ, "PYTHONPATH": str(REPO), "PYTHONIOENCODING": encoding}
    proc = subprocess.Popen([sys.executable, "-c", code], stdout=writer, env=env)
    os.close(writer)
    try:
        assert proc.wait(10) == 0
    finally:
        proc.kill()
        proc.wait()
    with open(reader, "rb") as end:
        got = end.read().lstrip(b"#")
    assert got == b"" or json.loads(got.decode(encoding))["exit_code"] == 2


def _refused_into(there: socket.socket):
    code = """
import sys
from bga import refusal
refusal._has_room = lambda out: True
def command():
    print("Error: why", file=sys.stderr)
    return 1
sys.exit(refusal.run(["analyze", "x", "--format", "json"], command, lambda *to: None))
"""
    env = {**os.environ, "PYTHONPATH": str(REPO)}
    return subprocess.run([sys.executable, "-c", code], stdout=there, stderr=-1, env=env, text=True, timeout=20)


def test_a_refusal_into_a_full_socket_waits_for_no_reader():
    ours, theirs = socket.socketpair()
    with ours, theirs:
        ours.setblocking(False)
        with pytest.raises(BlockingIOError):
            while True:
                ours.send(b"#" * 512)
        ours.setblocking(True)
        assert _refused_into(ours).returncode == 1


def test_a_refusal_into_a_reset_connection_is_no_traceback():
    with socket.create_server(("127.0.0.1", 0)) as server, socket.create_connection(server.getsockname()) as ours:
        theirs, _ = server.accept()
        theirs.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        theirs.close()  # a reset
        done = _refused_into(ours)
    assert done.returncode == 1 and "Traceback" not in done.stderr and "refused a write" in done.stderr
