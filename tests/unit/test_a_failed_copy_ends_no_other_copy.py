"""UX-1827/UX-1836/UX-2650: a copy, a reader or a sampler that fails is named and costs only itself; the build's report still lands."""

import errno
import json
import os
import subprocess
import threading

import pytest

from bga import progress
from tests.unit.test_an_interrupted_pool_stop_still_copies_the_books_out import (
    WRITES,
    _assert_the_books_are_out,
    _captured,
    _refuse,
)
from tools import bga_snapshot
from tools import bst_native_build_tracer as tracer

NO_THREAD = "can't start new thread"


def _refuse_threads(monkeypatch, *targets):
    """`Thread.start` as at a host's thread limit, for a thread whose target is one of `targets`."""
    real = threading.Thread.start

    def start(self):
        if getattr(self, "_target", None) is not None and self._target.__qualname__ in targets:
            raise RuntimeError(NO_THREAD)
        return real(self)

    monkeypatch.setattr(threading.Thread, "start", start)


@pytest.mark.parametrize("lost", WRITES)
def test_every_other_book_lands_when_one_is_refused(tmp_path, monkeypatch, capsys, lost):
    _refuse(tmp_path, monkeypatch, lost)
    caught = _captured(tmp_path, monkeypatch)
    assert isinstance(caught, tracer.BookRefused) and caught.returncode == 0, repr(caught)
    assert caught.errno == errno.ENOSPC and lost in str(caught.filename)
    _assert_the_books_are_out(tmp_path, caught, lost)
    assert not (tmp_path / lost).exists(), "no part of the refused one is left to read as the whole"
    said = capsys.readouterr().err
    assert said.count("a record of this capture was lost") == 1 and lost in said


def test_every_refused_book_is_named_and_the_first_is_raised(tmp_path, monkeypatch, capsys):
    for lost in WRITES:
        _refuse(tmp_path, monkeypatch, lost)
    caught = _captured(tmp_path, monkeypatch)
    assert isinstance(caught, tracer.BookRefused) and WRITES[0] in str(caught.filename)
    said = capsys.readouterr().err
    assert all(lost in said for lost in WRITES)
    assert (tmp_path / "trace.log").stat().st_size, "the raw log is out"


def test_an_error_that_is_no_os_error_ends_no_other_copy(tmp_path, monkeypatch):
    def broken(*_args, **_kw):
        raise RecursionError("too deep")

    monkeypatch.setattr(tracer, "_copy_invocation_log", broken)
    caught = _captured(tmp_path, monkeypatch)
    assert isinstance(caught, tracer.BookRefused) and "RecursionError: too deep" in str(caught)
    _assert_the_books_are_out(tmp_path, caught, WRITES[0])


def test_the_note_names_no_errno_that_is_not_one():
    stop = tracer.CaptureInterrupted("stopped", fault=tracer.BookRefused(RecursionError("too deep"), None))
    note = tracer._books_note(stop, "plane2.json")
    assert "too deep" in note and "errno" not in note


def test_a_copy_cut_part_way_leaves_nothing_but_a_device_alone(tmp_path, monkeypatch):
    source, target = tmp_path / "source", tmp_path / "target"
    source.write_text("a row\n" * 8)

    def short(reader, writer):
        writer.write(reader.read(9))
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(tracer.shutil, "copyfileobj", short)
    device = tmp_path / "device"
    device.symlink_to(os.devnull)  # a link, so a copy that removes it takes no device from the host
    for path in (target, device):
        with pytest.raises(OSError):
            tracer._copy_regular(str(source), str(path))
    assert not target.exists() and device.is_symlink()


def test_a_source_no_fd_is_left_for_is_a_failed_copy(tmp_path, monkeypatch):
    def none_left(path, flags):
        raise OSError(errno.EMFILE, "Too many open files", path)

    monkeypatch.setattr(tracer, "regular_file", none_left)
    with pytest.raises(OSError):
        tracer._copy_regular(str(tmp_path / "source"), str(tmp_path / "target"))


@pytest.fixture
def no_reader(monkeypatch):
    def ready():
        raise RuntimeError(NO_THREAD)

    progress.set_on_raw_log_ready(ready)
    yield
    progress.set_on_raw_log_ready(None)


def test_a_reader_that_cannot_start_costs_no_copy(tmp_path, monkeypatch, capsys, no_reader):
    assert _captured(tmp_path, monkeypatch) is None
    _assert_the_books_are_out(tmp_path, None)
    assert NO_THREAD in capsys.readouterr().err


def test_a_reader_that_cannot_start_costs_an_interrupted_capture_no_copy(tmp_path, monkeypatch, no_reader):
    from tests.unit.test_an_interrupted_pool_stop_still_copies_the_books_out import _interrupted_in_broker

    _interrupted_in_broker(monkeypatch)
    caught = _captured(tmp_path, monkeypatch)
    assert isinstance(caught, tracer.CaptureInterrupted) and caught.raw_log_refused is None
    assert all((tmp_path / name).exists() for name in WRITES[:3])


def test_a_compressor_refused_its_thread_compresses_after_the_report(tmp_path, monkeypatch):
    plain = tmp_path / bga_snapshot.RAW_LOG_NAME[:-3]
    _refuse_threads(monkeypatch, "RawLogCompressor._compress")

    def capture(_argv):
        plain.write_text("START\n")
        tracer.progress.raw_log_signals()
        with pytest.raises(RuntimeError):
            progress.raw_log_ready()
        return 0

    assert bga_snapshot._run_capture(capture, [], str(tmp_path), keep_raw=True) == 0
    assert (tmp_path / bga_snapshot.RAW_LOG_NAME).exists() and not plain.exists()


def test_a_sampler_refused_its_thread_leaves_the_build_running(tmp_path, monkeypatch, capsys):
    _refuse_threads(monkeypatch, "HostSampler._run", "ElementCpuSampler._run")
    host, cpu = tmp_path / "host.jsonl", tmp_path / "cpu.jsonl"
    ran = []
    element = tracer.ElementCpuSampler(str(cpu), str(tmp_path / "none"))
    with tracer.HostSampler(str(host)), element:
        element._write({"kind": "another writer's row"})
        ran.append(True)
    assert ran and tracer.read_host_samples(str(host))["samples"] == []
    assert "another writer's row" in cpu.read_text(), "the file stays open for its other writers"
    said = capsys.readouterr().err
    assert said.count(NO_THREAD) == 2 and "host CPU and memory" in said and "per-element CPU" in said


def _stub_run(monkeypatch, tmp_path, returncode):
    """`main run` over a build that leaves a whole trace and one refused record."""

    def build(_project, _cmd, raw_log_path, **_kw):
        with open(raw_log_path, "w", encoding="utf-8") as handle:
            handle.write("START pid=2 ppid=1 ts=1.0 element=a.bst cmd=/usr/bin/cc\n")
        raise tracer.BookRefused(OSError(errno.ENOSPC, "No space left on device", "argv.jsonl"), returncode)

    monkeypatch.setattr(tracer, "run_traced_build", build)
    (tmp_path / "project.conf").write_text("name: p\n")
    out = tmp_path / "plane2.json"
    return out, tracer.main(["run", str(tmp_path), str(out), "--", "bst", "build", "a.bst"])


@pytest.mark.parametrize("returncode, status", [(0, 1), (255, 255)])
def test_a_finished_build_that_lost_a_record_still_reports(tmp_path, monkeypatch, capsys, returncode, status):
    out, exited = _stub_run(monkeypatch, tmp_path, returncode)
    report = json.loads(out.read_text())
    assert exited == status and report["process_count"] == 1
    assert report["wrapped_command_exit_code"] == returncode, "the build's own status, not the capture's"
    assert ("The wrapped build failed" in capsys.readouterr().err) == bool(returncode)
    assert bga_snapshot._lost_a_record(exited) == (True, returncode)
    assert bga_snapshot._lost_a_record(77) == (False, 77)


def test_the_next_capture_does_not_inherit_the_loss(tmp_path, monkeypatch):
    _stub_run(monkeypatch, tmp_path, 0)
    monkeypatch.setattr(tracer, "run_traced_build", lambda *_a, **_k: (_ for _ in ()).throw(tracer.TraceError("no")))
    assert tracer.main(["run", str(tmp_path), str(tmp_path / "again.json"), "--", "bst", "build", "a.bst"]) == 1
    assert bga_snapshot._lost_a_record(1) == (False, 1)


def test_the_disk_is_really_full(tmp_path):
    """The copies onto a real full filesystem: each names itself, none leaves half a file."""
    script = tmp_path / "run.py"
    script.write_text(
        "import os, sys\n"
        f"sys.path.insert(0, {str(os.path.dirname(os.path.dirname(tracer.__file__)))!r})\n"
        "from tools import bst_native_build_tracer as t\n"
        "failed = []\n"
        "for name in 'abc':\n"
        "    with t._book(f'{sys.argv[1]}/{name}', failed):\n"
        "        t._copy_regular(sys.argv[2], f'{sys.argv[1]}/{name}')\n"
        "print(len(failed), sorted(os.listdir(sys.argv[1])), {e.errno for e in failed})\n"
    )
    full, source = tmp_path / "full", tmp_path / "source"
    full.mkdir()
    source.write_bytes(b"x" * 64 * 1024)
    done = subprocess.run(
        ["unshare", "-rm", "sh", "-c", 'mount -t tmpfs -o size=16k none "$1" && exec python3 "$2" "$1" "$3"', "sh"]
        + [str(full), str(script), str(source)],
        capture_output=True,
        text=True,
    )
    if "mount" in done.stderr or "unshare" in done.stderr:
        pytest.skip("this host makes no user namespace with a tmpfs")
    assert done.stdout.strip() == f"3 [] {{{errno.ENOSPC}}}", done.stdout + done.stderr
