"""UX-3774: what a command made is gone at any end that is not `kill -9`, with the status the signal gives."""

import contextlib
import errno
import io
import os
import shutil
import signal
import subprocess
import sys
import types
from pathlib import Path

import pytest

from bga import bundle, run_store, scratch
from bga.cli import main
from tests.capture_cells import Cell
from tools import bga_snapshot, bst_show_beside, capture_folder, process_tree
from tools import bst_native_build_tracer as tracer

REPO = Path(__file__).resolve().parents[2]
ENDS = [signal.SIGINT, signal.SIGTERM, signal.SIGHUP]

#: Makes a directory from the main thread and one from another, then says so and waits.
MAKER = """
import os, sys, threading, time
from bga import scratch
one = scratch.make("one-")
other = threading.Thread(target=lambda: (scratch.make("two-"), time.sleep(60)), daemon=True)
other.start()
while len(os.listdir(os.environ["TMPDIR"])) < 2: time.sleep(0.01)
print("made", flush=True)
time.sleep(60)
"""

BGA = "import sys; from bga.cli import main; sys.exit(main())"

#: The signal comes from inside `mkdir`, after the directory exists and before `make` returned.
BETWEEN = """
import os, sys
from bga import scratch
real = os.mkdir
def mkdir(*args):
    real(*args)
    os.kill(os.getpid(), int(sys.argv[1]))
os.mkdir = mkdir
scratch.make("one-")
"""

#: Waits for the other thread however long the machine keeps it: the second that a real end gives it is not what is asked.
PATIENT = """
from bga import scratch
class Patient:
    def __init__(self, lock): self.lock = lock
    def acquire(self, timeout): return self.lock.acquire()
    def __enter__(self): self.lock.acquire()
    def __exit__(self, *_): self.lock.release()
scratch._making = Patient(scratch._making)
"""

#: The same from another thread, whose `mkdir` comes between the handler's removal and the end.
FROM_A_THREAD = f"""{PATIENT}
import os, sys, threading, time
scratch.make("zero-")
real = os.mkdir
def mkdir(*args):
    os.kill(os.getpid(), int(sys.argv[1]))
    time.sleep(0.3)
    real(*args)
os.mkdir, remove = mkdir, scratch.remove
scratch.remove = lambda path: (remove(path), time.sleep(0.6))
threading.Thread(target=scratch.make, args=("one-",)).start()
time.sleep(60)
"""

#: One signal removes many files; a second of any kind comes while it does.
MANY_FILES = """
import os, signal, shutil, sys
from bga import scratch
path = scratch.make("one-")
for n in range(50): open(f"{path}/{n}", "w").close()
real = os.unlink
def unlink(*args, **more):
    real(*args, **more)
    os.kill(os.getpid(), int(sys.argv[1]))
os.unlink = unlink
"""


#: A SIGINT as the first of the handlers is changed.
AS_IT_BEGINS = """
import os, signal
from bga import scratch
scratch.make("one-")
real = signal.signal
def change(sig, how):
    os.kill(os.getpid(), signal.SIGINT)
    return real(sig, how)
signal.signal = change
"""

#: The same while another thread, as a server's for each open connection, takes the signal.
AND_A_THREAD = """
import threading
threading.Thread(target=lambda: threading.Event().wait(), daemon=True).start()
"""


def _env(tmp_path):
    return {**os.environ, "TMPDIR": str(tmp_path), "HOME": str(tmp_path), "PYTHONPATH": str(REPO)}


@pytest.mark.parametrize("sig", ENDS, ids=lambda sig: sig.name)
def test_a_signal_removes_what_was_made_and_keeps_its_status(tmp_path, sig):
    proc = subprocess.Popen(
        [sys.executable, "-c", MAKER], env=_env(tmp_path), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True
    )
    assert proc.stdout.readline() == "made\n" and len(os.listdir(tmp_path)) == 2
    proc.send_signal(sig)
    assert proc.wait(60) == -sig
    assert os.listdir(tmp_path) == []


@pytest.mark.parametrize("sig", ENDS, ids=lambda sig: sig.name)
@pytest.mark.parametrize("code", [BETWEEN, FROM_A_THREAD], ids=["the main thread", "another"])
def test_a_signal_in_the_instant_a_directory_is_made_finds_it_listed(tmp_path, code, sig):
    done = subprocess.run(
        [sys.executable, "-c", code, str(int(sig))], env=_env(tmp_path), capture_output=True, timeout=60
    )
    assert done.returncode == -sig and os.listdir(tmp_path) == []


@pytest.mark.parametrize("sig", ENDS, ids=lambda sig: sig.name)
@pytest.mark.parametrize("threads", ["", AND_A_THREAD], ids=["one thread", "two"])
@pytest.mark.parametrize("ends", ["by a signal", "by itself"])
def test_a_second_signal_waits_until_all_of_it_is_gone(tmp_path, sig, ends, threads):
    MANY = threads + MANY_FILES + ("os.kill(os.getpid(), signal.SIGTERM)" if ends == "by a signal" else "")
    done = subprocess.run(
        [sys.executable, "-c", MANY, str(int(sig))], env=_env(tmp_path), capture_output=True, timeout=60
    )
    assert done.returncode in (-signal.SIGTERM, -sig, 0) and os.listdir(tmp_path) == []


def test_a_ctrl_c_as_the_removal_begins_does_not_cut_it(tmp_path):
    done = subprocess.run([sys.executable, "-c", AS_IT_BEGINS], env=_env(tmp_path), capture_output=True, timeout=60)
    assert done.returncode in (0, -signal.SIGINT) and os.listdir(tmp_path) == []


@pytest.mark.skipif(os.geteuid() != 0 or not shutil.which("unshare"), reason="needs root")
def test_pid_1_of_a_container_ends_too(tmp_path):
    code = (
        "import os, signal; from bga import scratch; scratch.make('one-'); os.kill(1, signal.SIGTERM); print('runs on')"
    )
    done = subprocess.run(
        ["unshare", "-pf", sys.executable, "-c", code], env=_env(tmp_path), capture_output=True, timeout=60
    )
    assert (done.returncode, done.stdout, os.listdir(tmp_path)) == (128 + signal.SIGTERM, b"", [])


@pytest.fixture
def nothing_listed(monkeypatch):
    """A bundle that an earlier test of this process opened is listed until the process ends."""
    monkeypatch.setattr(scratch, "_made", {})


@pytest.mark.usefixtures("nothing_listed")
def test_the_handlers_stand_while_a_directory_does():
    """A program that calls `bga` keeps none, and one of its own is left alone."""
    before = [signal.getsignal(sig) for sig in scratch._ENDS]
    with scratch.directory("one-") as one:
        with scratch.directory("two-"):
            pass
        assert os.path.isdir(one) and [signal.getsignal(sig) for sig in scratch._ENDS] == [scratch._end] * 2
    assert before == [signal.SIG_DFL] * 2 == [signal.getsignal(sig) for sig in scratch._ENDS]
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    try:
        with scratch.directory("one-"):
            assert signal.getsignal(signal.SIGHUP) is signal.SIG_IGN
        assert signal.getsignal(signal.SIGHUP) is signal.SIG_IGN
    finally:
        signal.signal(signal.SIGHUP, signal.SIG_DFL)


@pytest.mark.usefixtures("nothing_listed")
def test_a_handler_changes_with_its_signals_held(monkeypatch):
    """Python drops one that comes between the kernel's look and its own."""
    real, held = signal.signal, []

    def change(sig, how):
        held.append(set(scratch._ENDS) <= signal.pthread_sigmask(signal.SIG_BLOCK, ()))
        return real(sig, how)

    monkeypatch.setattr(signal, "signal", change)
    with scratch.directory("one-"):
        pass
    assert held == [True] * 4 and not signal.pthread_sigmask(signal.SIG_BLOCK, ()) & set(scratch._ENDS)


def test_another_thread_makes_none_after_the_removal(tmp_path):
    """The page's timeline, asked for as Ctrl-C came."""
    code = f"""{PATIENT}
import atexit, threading, time
atexit.unregister(scratch._remove_all)
go = threading.Event()
threading.Thread(target=lambda: (go.wait(), scratch.make("late-")), daemon=True).start()
atexit.register(lambda: (go.set(), time.sleep(0.3)))
atexit.register(scratch._remove_all)
"""
    done = subprocess.run([sys.executable, "-c", code], env=_env(tmp_path), capture_output=True, timeout=60)
    assert done.returncode == 0 and os.listdir(tmp_path) == []


def test_a_fork_removes_nothing_of_its_parents(tmp_path):
    code = """
import os, sys
from bga import scratch
path = scratch.make("one-")
if not os.fork():
    sys.exit(0)
os.wait()
print(os.path.isdir(path))
"""
    done = subprocess.run([sys.executable, "-c", code], env=_env(tmp_path), capture_output=True, text=True, timeout=60)
    assert done.stdout == "True\n" and os.listdir(tmp_path) == []


@pytest.fixture(scope="module")
def packed(tmp_path_factory):
    """A bundle of one synthetic run."""
    root = tmp_path_factory.mktemp("packed")
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        main(["gen-synthetic", "--store", str(root / "demo")])
    archive, _manifest = bundle.export(run_store.list_runs(str(root / "demo"))[0], str(root / "it.tgz"))
    return archive


@pytest.mark.parametrize("sig", ENDS, ids=lambda sig: sig.name)
def test_a_viewed_bundle_leaves_no_copy(tmp_path, packed, sig):
    """UX-3740."""
    proc = subprocess.Popen(
        [sys.executable, "-u", "-c", BGA, "view", packed, "--no-browser"],
        env=_env(tmp_path),
        cwd=tmp_path,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    assert any(line.startswith("Serving ") for line in proc.stdout)
    made = os.listdir(tmp_path)
    proc.send_signal(sig)
    said = proc.communicate(timeout=60)[0]
    assert [name for name in made if name.startswith("bga-bundle")], made
    assert proc.returncode in ((0, 130, -sig) if sig == signal.SIGINT else (-sig,)), said
    assert os.listdir(tmp_path) == []


def test_a_bundle_is_loaded_whole_or_not_at_all(tmp_path, packed, monkeypatch):
    """A part of one refused the next load as another capture."""

    def stops(archive, infos, target):
        os.makedirs(target)
        Path(target, "part").write_text("x")
        raise KeyboardInterrupt

    (tmp_path / "project.conf").write_text("name: p\n")
    with monkeypatch.context() as patch:
        patch.setattr(bundle, "_write_members", stops)
        with pytest.raises(KeyboardInterrupt):
            bundle.load(packed, str(tmp_path))
    assert run_store.list_runs(str(tmp_path)) == []
    assert os.listdir(run_store.runs_dir(str(tmp_path))) == []
    target, _manifest = bundle.load(packed, str(tmp_path))
    assert run_store.list_runs(str(tmp_path)) == [target]


def test_two_loads_at_once_and_a_store_on_another_disk(tmp_path, packed, monkeypatch):
    """The other load's rename comes between this one's look and its own; `.bga/runs` may be a link to another disk."""
    (tmp_path / "project.conf").write_text("name: p\n")
    (tmp_path / ".bga").mkdir()
    (tmp_path / "disk").mkdir()
    (tmp_path / ".bga" / "runs").symlink_to(tmp_path / "disk")
    write = bundle._write_members

    def other_first(archive, infos, target):
        monkeypatch.setattr(bundle, "_write_members", write)
        assert os.path.dirname(os.path.dirname(os.path.realpath(target))) == str(tmp_path / "disk")
        assert run_store.list_snapshots(str(tmp_path)) == []
        bundle.load(packed, str(tmp_path))
        write(archive, infos, target)

    monkeypatch.setattr(bundle, "_write_members", other_first)
    target, _manifest = bundle.load(packed, str(tmp_path))
    assert run_store.list_runs(str(tmp_path)) == [target] and len(os.listdir(tmp_path / "disk")) == 1


def test_a_bundle_that_is_there_is_not_written_again(tmp_path, packed, monkeypatch):
    """A signal while it was left files of 0 bytes, and the next load refused them as another capture's."""
    (tmp_path / "project.conf").write_text("name: p\n")
    target, _manifest = bundle.load(packed, str(tmp_path))
    monkeypatch.setattr(bundle, "_write_members", None)
    assert bundle.load(packed, str(tmp_path))[0] == target


@pytest.mark.parametrize("sweeps", ["a load", "a prune", "a dry run"])
def test_what_a_killed_load_left_goes_with_the_next(tmp_path, packed, sweeps):
    (tmp_path / "project.conf").write_text("name: p\n")
    runs = Path(run_store.runs_dir(str(tmp_path)))
    for name in ("old", "new"):
        (runs / f"{run_store.LOADING}{name}" / "part").mkdir(parents=True)
    os.utime(runs / f"{run_store.LOADING}old", (1, 1))
    if sweeps == "a load":
        bundle.load(packed, str(tmp_path))
    else:
        dry = ["--dry-run"] if sweeps == "a dry run" else []
        assert bga_snapshot.main(["--project", str(tmp_path), "--prune", "--keep", "5", *dry]) == 0
    left = {path.name[len(run_store.LOADING) :] for path in runs.glob(f"{run_store.LOADING}*")}
    assert left == ({"new", "old"} if sweeps == "a dry run" else {"new"})


def test_a_store_that_refuses_the_rename_says_so(tmp_path, packed, monkeypatch):
    (tmp_path / "project.conf").write_text("name: p\n")

    def refuses(*_args):
        raise PermissionError(errno.EACCES, "Permission denied")

    monkeypatch.setattr(os, "rename", refuses)
    with pytest.raises(bundle.BundleError, match="Permission denied"):
        bundle.load(packed, str(tmp_path))
    assert os.listdir(run_store.runs_dir(str(tmp_path))) == []


def test_a_signal_just_after_the_snapshots_directory_is_made_leaves_none(tmp_path):
    with Cell(
        tmp_path, drive="snapshot", patch="hit(bga_snapshot.run_store, 'new_snapshot_dir', 15, after=True)"
    ) as cell:
        cell.start()
        assert cell.wait() == 128 + signal.SIGTERM, cell.said()
        assert os.listdir(run_store.runs_dir(str(cell.project))) == []


@pytest.mark.parametrize("where", ["_producer_stamp", "_capture_context"])
def test_a_stop_before_the_capture_proper_leaves_no_snapshot(tmp_path, monkeypatch, where):
    def stops(*_args, **_more):
        raise KeyboardInterrupt

    (tmp_path / "project.conf").write_text("name: p\nmin-version: 2.0\n")
    monkeypatch.setattr(bga_snapshot, where, stops)
    with pytest.raises(KeyboardInterrupt):
        bga_snapshot.take_snapshot(str(tmp_path), ["bst", "build", "a.bst"], {})
    assert os.listdir(run_store.runs_dir(str(tmp_path))) == []


def test_the_shows_sweep_ends_by_the_clock(monkeypatch):
    """UX-2434: a member that SIGKILL does not end, as one in D, held it for 100 looks at /proc."""
    beside = bst_show_beside.ShowBeside.__new__(bst_show_beside.ShowBeside)
    beside.proc = types.SimpleNamespace(pid=2**22 + 1)

    clock = types.SimpleNamespace(now=0.0, monotonic=lambda: clock.now, sleep=lambda _s: None)

    def looks(_sid):
        clock.now += 0.05
        return [2**22 + 2]

    monkeypatch.setattr(bst_show_beside, "session_pids", looks)
    monkeypatch.setattr(bst_show_beside, "GRACE_S", 0.3)
    monkeypatch.setattr(bst_show_beside, "time", clock)
    beside._sweep()
    assert 0.3 <= clock.now < 0.4


@pytest.mark.parametrize("trace", ["a corpse", "no row"])
def test_the_kill_step_does_not_wait_for_the_machines_other_work(monkeypatch, trace):
    """A process of another's dies in every scan: each held the step for one more look, up to `ROUNDS_S`."""
    build = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], start_new_session=True)
    scanned, times = (
        process_tree._scanned,
        [],
    )  # for each look, whether the build is stopped: then it is about to be killed

    def busy():
        rows, whole = scanned()
        times.append(build.pid in rows and rows[build.pid].state == "T")
        if trace == "no row":
            return rows, False
        other = next(iter(rows.values()))
        return {**rows, 2**22 + len(times): other._replace(ppid=2**22, state="Z", threads=1, start=len(times))}, whole

    monkeypatch.setattr(process_tree, "_scanned", busy)
    try:
        process_tree.kill(lambda rows: {(build.pid, rows[build.pid].start)} if not rows[build.pid].dead else set())
        assert sum(times) < 20
        assert build.wait(5) == -signal.SIGKILL
    finally:
        build.kill()
        build.wait()


def test_an_extraction_sweeps_what_a_killed_one_left(tmp_path):
    """And no directory of another run's, nor of the user's."""
    run, end = tmp_path / ("run" * 80), "0" * 32
    with tracer._whole_run_or_none(str(run)) as new:
        named = os.path.basename(os.path.dirname(new))[:-32]
    shutil.rmtree(run)
    kept = [f".extracting-{'1' * 16}-{end}", f"{named}mine", f"{named}{end}1"]
    for name in (*kept, named + end):
        (tmp_path / name).mkdir()
    with tracer._whole_run_or_none(str(run)) as new:
        os.mkdir(new)
        Path(new, "graph.json").write_text("{}")
    assert sorted(os.listdir(tmp_path)) == sorted([*kept, run.name]) and os.listdir(run) == ["graph.json"]


@pytest.mark.parametrize("written", [False, True])
def test_an_interrupted_analysis_says_where_the_earlier_report_is(tmp_path, written):
    report = tmp_path / "plane2.json"
    report.write_text("{}")
    report.rename(aside := f"{report}{capture_folder.SUFFIX}")
    if written:
        report.write_text("{}")
    said = tracer.format_post_build_interrupt(str(report), None, None, None)
    assert (f"is not this build's: {aside}" in said) is not written
