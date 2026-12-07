"""UX-1430: the raw log is gzipped on a thread once it is moved out of the
scratch, while the Plane 2 report still reads the plain copy.

3,335 elements, 248,545 processes, spine on: report 23.1 s and gzip 5.0 s
in series -> 23.4 s together, the `.gz` byte-identical once unpacked.
"""

import gzip
import os
import threading
import time

import pytest

from bga import progress
from tools import bga_snapshot
from tools.bga_snapshot import RawLogCompressor, take_snapshot

PAYLOAD = b"START pid=1 ppid=0 ts=1.0 element=a.bst inv=1 cmd=cc\n" * 20000


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "project.conf").write_text("name: p\nmin-version: 2.0\n")
    return str(root)


def _wait_for(path, seconds=10.0):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if os.path.exists(path):
            return True
        time.sleep(0.01)
    return False


class TestTheCompressionRunsDuringTheReport:
    def test_it_starts_with_the_report_and_publishes_after_it(self, project, monkeypatch):
        import tools.bst_native_build_tracer as tracer

        seen = {}

        def fake_capture(argv):
            plain = argv[argv.index("--raw-log") + 1]
            with open(plain, "wb") as handle:
                handle.write(PAYLOAD)
            progress.raw_log_ready()
            with progress.timed("Plane 2 report"):
                seen["began"] = _wait_for(plain + ".gz.partial")
                for thread in threading.enumerate():
                    if thread.name == "raw-log-gzip":
                        thread.join(10)
                seen["unpublished"] = not os.path.exists(plain + ".gz")
                with open(plain, "rb") as handle:  # the report's own read, after the thread's
                    seen["read"] = handle.read() == PAYLOAD
            seen["snapshot"] = os.path.dirname(plain)
            return 0

        monkeypatch.setattr(tracer, "main", fake_capture)
        progress.reset_ledger()
        take_snapshot(project, ["bst", "build", "all.bst"], {"trace_opens": False, "trace_spine": "off"})

        snapshot = seen["snapshot"]
        assert seen["began"], "nothing was compressing while the report ran"
        assert seen["unpublished"], "the .gz was published while the report could still read the plain log"
        assert seen["read"], "the plain log was gone or short while the report read it"
        assert sorted(n for n in os.listdir(snapshot) if n.startswith("plane2.log")) == ["plane2.log.gz"]
        with gzip.open(os.path.join(snapshot, "plane2.log.gz"), "rb") as handle:
            assert handle.read() == PAYLOAD

    def test_a_failed_thread_falls_back_to_compressing_in_line(self, project, monkeypatch):
        import tools.bst_native_build_tracer as tracer

        seen = {}

        def fake_capture(argv):
            plain = argv[argv.index("--raw-log") + 1]
            with open(plain, "wb") as handle:
                handle.write(PAYLOAD)
            progress.raw_log_ready()
            with progress.timed("Plane 2 report"):
                pass
            seen["snapshot"] = os.path.dirname(plain)
            return 0

        def failing(self):
            self.error = OSError("disk full")

        monkeypatch.setattr(tracer, "main", fake_capture)
        monkeypatch.setattr(RawLogCompressor, "_compress", failing)
        progress.reset_ledger()
        take_snapshot(project, ["bst", "build", "all.bst"], {"trace_opens": False, "trace_spine": "off"})
        names = sorted(n for n in os.listdir(seen["snapshot"]) if n.startswith("plane2.log"))
        assert names == ["plane2.log.gz"], names

    def test_no_phase_starts_it_only_the_ready_signal(self, tmp_path):
        (tmp_path / "plane2.log").write_bytes(PAYLOAD)
        compressor = RawLogCompressor(str(tmp_path))
        progress.set_on_raw_log_ready(compressor.start)
        try:
            with progress.timed("before the build", before_build=True):
                pass
            with progress.timed("raw log copy-out"):
                pass
            assert compressor.thread is None, "a phase opening started the gzip before the log was moved"
            progress.raw_log_ready()
            assert compressor.thread is not None
        finally:
            progress.set_on_raw_log_ready(None)
            compressor.finish()

    def test_the_placeholder_is_never_what_gets_saved(self, project, monkeypatch):
        """The tracer's order: an empty placeholder, the copy-out phase, the move, the report."""
        import tools.bst_native_build_tracer as tracer

        seen = {}

        def capture_in_production_order(argv):
            plain = argv[argv.index("--raw-log") + 1]
            open(plain, "w").close()  # run_traced_build's up-front truncate
            scratch = os.path.join(os.path.dirname(plain), "scratch-trace.log")
            with open(scratch, "wb") as handle:
                handle.write(PAYLOAD)
            with progress.timed("raw log copy-out"):
                time.sleep(0.05)  # room for a gzip started too early to read the empty placeholder
                tracer.move_out(scratch, plain)
            progress.raw_log_ready()
            with progress.timed("Plane 2 report"), open(plain, "rb") as handle:
                seen["report"] = len(handle.read())
            seen["snapshot"] = os.path.dirname(plain)
            return 0

        monkeypatch.setattr(tracer, "main", capture_in_production_order)
        progress.reset_ledger()
        take_snapshot(project, ["bst", "build", "all.bst"], {"trace_opens": False, "trace_spine": "off"})
        assert seen["report"] == len(PAYLOAD)
        with gzip.open(os.path.join(seen["snapshot"], "plane2.log.gz"), "rb") as handle:
            assert handle.read() == PAYLOAD, "the saved raw trace is not the moved log"

    def test_the_tracer_signals_ready_after_the_move(self):
        """`publish_raw_log` calls `progress.raw_log_ready()` after `move_out`, outside its timed phase."""
        import ast
        import inspect
        import textwrap

        import tools.bst_native_build_tracer as tracer

        source = textwrap.dedent(inspect.getsource(tracer.publish_raw_log))
        calls = [
            (node.lineno, ast.unparse(node.func))
            for node in ast.walk(ast.parse(source))
            if isinstance(node, ast.Call) and ast.unparse(node.func) in ("move_out", "progress.raw_log_ready")
        ]
        order = [name for _, name in sorted(calls)]
        assert order == ["move_out", "progress.raw_log_ready"], order


class TestWhatItWrites:
    def test_level_six_and_the_plain_name_in_the_header(self, tmp_path, monkeypatch):
        seen = {}
        real = gzip.GzipFile

        def spy(*args, **kwargs):
            seen.update(kwargs)
            return real(*args, **kwargs)

        monkeypatch.setattr(bga_snapshot.gzip, "GzipFile", spy)
        (tmp_path / "plane2.log").write_bytes(PAYLOAD)
        compressor = RawLogCompressor(str(tmp_path))
        compressor.start()
        assert compressor.finish()
        assert seen["compresslevel"] == bga_snapshot.RAW_LOG_COMPRESSLEVEL == 6
        header = (tmp_path / "plane2.log.gz").read_bytes()
        assert header[10:21] == b"plane2.log\x00", header[:24]

    def test_a_failed_compression_leaves_the_plain_log_and_no_partial(self, tmp_path, monkeypatch):
        (tmp_path / "plane2.log").write_bytes(PAYLOAD)

        def broken(*args, **kwargs):
            raise OSError("disk full")

        monkeypatch.setattr(bga_snapshot.shutil, "copyfileobj", broken)
        compressor = RawLogCompressor(str(tmp_path))
        compressor.start()
        assert compressor.finish() is False
        assert sorted(os.listdir(tmp_path)) == ["plane2.log"]

    def test_never_started_hands_back_to_the_synchronous_path(self, tmp_path):
        assert RawLogCompressor(str(tmp_path)).finish() is False


class TestOnlyAWholeCopyIsPublished:
    def test_a_non_os_error_mid_copy_keeps_the_plain_log(self, tmp_path, monkeypatch):
        """A `MemoryError` after four bytes would close a valid gzip of a prefix."""
        (tmp_path / "plane2.log").write_bytes(PAYLOAD)

        def four_bytes_then(source, target, length=0):
            target.write(source.read(4))
            raise MemoryError

        monkeypatch.setattr(bga_snapshot.shutil, "copyfileobj", four_bytes_then)
        compressor = RawLogCompressor(str(tmp_path))
        compressor.start()
        assert compressor.finish() is False
        assert sorted(os.listdir(tmp_path)) == ["plane2.log"]
        assert (tmp_path / "plane2.log").read_bytes() == PAYLOAD

    def test_an_interrupt_before_the_thread_opens_leaves_no_partial(self, tmp_path, monkeypatch):
        (tmp_path / "plane2.log").write_bytes(PAYLOAD)
        gate = threading.Event()

        def gated_open(*args, **kwargs):
            gate.wait(10)
            return open(*args, **kwargs)

        monkeypatch.setattr(bga_snapshot, "open", gated_open, raising=False)
        compressor = RawLogCompressor(str(tmp_path))
        compressor.start()
        aborting = threading.Thread(target=compressor.abandon)
        aborting.start()
        time.sleep(0.05)
        gate.set()
        aborting.join(10)
        compressor.thread.join(10)
        assert sorted(os.listdir(tmp_path)) == ["plane2.log"]

    def test_an_interrupt_during_the_final_wait_leaves_no_partial(self, project, monkeypatch):
        """SIGINT while `finish` waits on a copy still in flight: the partial is the tail's to remove."""
        import tools.bst_native_build_tracer as tracer

        seen, gate, copying = {}, threading.Event(), threading.Event()
        real_copy = bga_snapshot.shutil.copyfileobj

        def held_copy(source, target, length=0):
            copying.set()
            gate.wait(10)
            return real_copy(source, target, length=length)

        def fake_capture(argv):
            plain = argv[argv.index("--raw-log") + 1]
            with open(plain, "wb") as handle:
                handle.write(PAYLOAD)
            progress.raw_log_ready()
            with progress.timed("Plane 2 report"):
                pass
            seen["snapshot"] = os.path.dirname(plain)
            return 0

        def interrupted_finish(self):
            copying.wait(10)
            threading.Timer(0.05, gate.set).start()
            raise KeyboardInterrupt

        monkeypatch.setattr(tracer, "main", fake_capture)
        monkeypatch.setattr(bga_snapshot.shutil, "copyfileobj", held_copy)
        monkeypatch.setattr(RawLogCompressor, "finish", interrupted_finish)
        progress.reset_ledger()
        with pytest.raises(KeyboardInterrupt):
            take_snapshot(project, ["bst", "build", "all.bst"], {"trace_opens": False, "trace_spine": "off"})
        names = sorted(n for n in os.listdir(seen["snapshot"]) if n.startswith("plane2.log"))
        assert names == ["plane2.log"], names
