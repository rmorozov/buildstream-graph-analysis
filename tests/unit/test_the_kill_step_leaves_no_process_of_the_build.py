"""UX-1931, with UX-2431: after a stop, nothing of the build runs, and nothing that is not the build's was signalled.

The fakes' casd leaves its group (setpgrp) and ignores SIGHUP, SIGINT and SIGTERM, as buildbox-casd leaves bst's."""

import contextlib
import errno
import io
import os
import platform
import re
import select
import shutil
import signal
import subprocess
import sys
import threading
import time
import types
import uuid

import pytest

from tests import capture_cells
from tests.capture_cells import Cell
from tools import bst_run_wrapped, process_tree
from tools.jobserver import keeper

INT, TERM, KILL = signal.SIGINT, signal.SIGTERM, signal.SIGKILL
SYS_EXIT = 60 if platform.machine() == "x86_64" else 93  # exit(2): this thread alone

#: A `bst` that ignores what `ignored` names, its casd, and a mark once both are set.
BUILD = """
import os, signal, subprocess, sys, time
def deaf():
    os.setpgrp()
    for sig in (1, 2, 15): signal.signal(sig, signal.SIG_IGN)
for sig in {ignored}: signal.signal(sig, signal.SIG_IGN)
casd = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"], preexec_fn=deaf)
print(casd.pid, flush=True)
time.sleep(120)
"""


@pytest.fixture
def tag():
    """An environment tag; whatever still carries it when the test ends is killed."""
    name = uuid.uuid4().hex
    yield {"env": {**os.environ, "PYTHONPATH": str(capture_cells.REPO), "CELL_TAG": name}, "tag": f"CELL_TAG={name}"}
    for pid in capture_cells.tagged(f"CELL_TAG={name}"):
        with contextlib.suppress(OSError):
            os.kill(pid, KILL)


@pytest.fixture
def quick(monkeypatch):
    monkeypatch.setattr(bst_run_wrapped, "TERM_WAIT_S", 1)
    monkeypatch.setattr(bst_run_wrapped, "KILL_WAIT_S", 5)
    monkeypatch.setattr(process_tree, "TERM_S", 0.3)


def _build(tag, ignored=(2, 15), launch=None):
    """The fake build in its own session, ready, and its casd's pid."""
    argv = [sys.executable, "-c", BUILD.format(ignored=ignored)]
    proc = (launch or bst_run_wrapped.start_build)(argv, env=tag["env"], stdout=subprocess.PIPE)
    return proc, int(proc.stdout.readline())


def _run(tag, code: str) -> str:
    """`code` in a process of its own (a subreaper, a pid of its own); its stdout."""
    done = subprocess.run([sys.executable, "-c", code], env=tag["env"], capture_output=True, text=True, timeout=110)
    assert done.returncode == 0, done.stderr
    return done.stdout


@pytest.mark.parametrize("ignored", [(2,), (2, 15)], ids=["ends at SIGTERM", "ends at SIGKILL"])
def test_the_builds_casd_goes_with_a_library_callers_escalation(tag, quick, ignored):
    """UX-2431: no owner and no sweep, so `shutdown_build_group` itself ends bst's session."""
    proc, _casd = _build(tag, ignored)
    assert bst_run_wrapped.shutdown_build_group(proc, grace=0.3) is False
    assert proc.returncode == (-TERM if ignored == (2,) else -KILL)
    assert capture_cells.free_of(tag["tag"]) == {}


@pytest.mark.parametrize(
    "wrapper",
    [None, "#!/bin/sh\nbst build core.bst\necho after\n", "#!/bin/sh\nexec timeout -k 1 600 bst build core.bst\n"],
    ids=["direct", "sh", "timeout -k 1"],
)
def test_three_ctrl_c_end_a_build_that_ignores_them(tmp_path, wrapper):
    """The second and third, 1.5 s apart, each end the wait under way; `timeout -k` kills the shim, not its bst."""
    with Cell(tmp_path, mode="stubborn", wrapper=wrapper) as cell:
        cell.start()
        cell.built()
        cell.kill(INT, INT, INT, gap=1.5)
        assert cell.wait() == 128 + INT
        assert "interrupted again after" in cell.said() and "sending SIGKILL" in cell.said()
        assert cell.left() == {}


NO_PIDFD = {
    "as it is": "",
    "absent": "del os.pidfd_open\n",
    "ENOSYS": "def none(*_): raise OSError(errno.ENOSYS, 'Function not implemented')\nos.pidfd_open = none\n",
}


@pytest.mark.parametrize("how", NO_PIDFD)
def test_the_serial_shows_casd_is_swept_and_named(tmp_path, how):
    """`subprocess.run` SIGKILLs the pre-build `bst show`; attack 2: with no pidfd the sweep falls back to the number."""
    with Cell(tmp_path, mode="slowshow", before=NO_PIDFD[how]) as cell:
        (cell.project / "project.conf").write_text("name: proj\nmin-version: 2.0\n# (@)\n")
        cell.start()
        cell.built()
        cell.kill(INT)
        assert cell.wait() == 128 + INT
        assert cell.left() == {}
        named = [line for line in cell.said().splitlines() if "ended what the capture had left running: " in line]
        assert len(named) == 1 and "buildbox-casd (" in named[0]


def test_an_exception_is_swept_after_as_a_signal_is(tag):
    """Attack 3: a body that raises leaves nothing of its own running, orphans included."""
    code = """
import subprocess, sys, time
from tools import capture_owner as c
def body():
    c.current().adopt()  # as the build's stop does
    subprocess.run([sys.executable, "-c", "import subprocess, sys; subprocess.Popen([sys.executable, '-c', "
        "'import time; time.sleep(120)'], stdout=subprocess.DEVNULL, start_new_session=True)"])
    raise RuntimeError("no signal")
sys.exit(c.entry(body, process=True))"""
    done = subprocess.run([sys.executable, "-c", code], env=tag["env"], capture_output=True, text=True, timeout=60)
    assert done.returncode == 1 and "RuntimeError: no signal" in done.stderr
    assert "bga: ended what the capture had left running: " in done.stderr
    assert capture_cells.free_of(tag["tag"]) == {}


def test_what_ran_before_the_capture_is_left_alone(tmp_path):
    """`sleep & exec bga ...`: the shell's child is ours by its parent, and no process of the capture."""
    with Cell(tmp_path) as cell:
        cell.argv = ["sh", "-c", 'KIND=before sleep 100 & exec "$@"', "sh", *cell.argv]
        cell.start()
        cell.built()
        cell.kill(INT)
        assert cell.wait() == 128 + INT
        left = capture_cells.until(lambda: len(found := capture_cells.tagged(cell.tag)) <= 1 and (found or {"none": 0}))
        assert list(left.values()) == ["sleep 100 "] and "sleep" not in cell.said()


def test_a_stop_with_no_descriptor_free_still_ends_casd(tag):
    """The owner gives its spares back as a stop begins: something in the process took every other one."""
    code = """
import os, resource, signal, subprocess, sys, time
from tools import capture_owner as c, process_tree
process_tree.TERM_S = 0.3
def body():
    resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
    child = subprocess.Popen([sys.executable, "-c", "import signal, time; signal.signal(15, 1); "
                              "print(flush=True); time.sleep(100)"], stdout=subprocess.PIPE, start_new_session=True)
    child.stdout.readline()
    held = []
    try:
        while True: held.append(os.open("/dev/null", os.O_RDONLY))
    except OSError:
        os.kill(os.getpid(), signal.SIGINT)
        time.sleep(60)
sys.exit(c.entry(body, process=True))"""
    done = subprocess.run([sys.executable, "-c", code], env=tag["env"], capture_output=True, text=True, timeout=60)
    assert done.returncode == 128 + INT and "ended what the capture had left" in done.stderr, done.stderr
    assert capture_cells.free_of(tag["tag"]) == {}


def test_a_sent_signal_never_reaches_a_number_reused(tag):
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], env=tag["env"])
    pid, start = process_tree.identity(child.pid)
    assert process_tree.send((pid, start - 1), KILL) is False
    time.sleep(0.2)
    assert child.poll() is None
    child.kill()
    child.wait()


def test_the_sweep_lets_a_process_end_by_itself_first(tag):
    """SIGTERM, then `TERM_S`: one that closes its files on it is not cut."""
    # `os.write`: a `print` in the handler is refused as reentrant while the first line is still being flushed
    code = "import os, signal, time\ndef end(*_): time.sleep(0.5); os.write(1, b'closed\\n'); os._exit(0)\n"
    code += "signal.signal(15, end); print('up', flush=True); [time.sleep(0.2) for _ in range(300)]"
    child = subprocess.Popen([sys.executable, "-c", code], env=tag["env"], stdout=subprocess.PIPE, text=True)
    assert child.stdout.readline() == "up\n"
    process_tree.end(lambda rows: process_tree.living(rows, {child.pid} & set(rows)), told=False)
    assert child.communicate(timeout=60)[0] == "closed\n" and child.returncode == 0


def test_a_send_with_one_free_descriptor_uses_the_number(tag):
    """Attack 2: the pidfd takes the last one, so the start time could not be read beside it."""
    code = """
import os, resource, signal, subprocess, sys
from tools import process_tree as pt
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
member = pt.identity(child.pid)
resource.setrlimit(resource.RLIMIT_NOFILE, (max(map(int, os.listdir("/proc/self/fd"))) + 1,) * 2)
print(pt.send(member, signal.SIGKILL), child.wait(30))
"""
    assert _run(tag, code) == "True -9\n"


def test_only_what_is_gone_is_named(tag, monkeypatch, capsys):
    """Attack 2: a process the kernel would not let us signal is still running, and stderr says so."""
    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], env=tag["env"])
    member = process_tree.identity(proc.pid)
    monkeypatch.setattr(process_tree, "send", lambda *_: False)
    for name in ("TERM_S", "ROUNDS_S", "KILLED_S"):
        monkeypatch.setattr(process_tree, name, 0.2)
    process_tree.end(lambda rows: process_tree.living(rows, [proc.pid]))
    said = capsys.readouterr().err
    assert f"could not end what the capture left running: {process_tree.scan()[proc.pid].name} ({proc.pid})" in said
    assert "bga: ended" not in said and process_tree.alive(member)
    proc.kill()
    proc.wait()


def test_a_reaped_leaders_number_is_not_signalled(tag, quick):
    """Attack 6: the wrapper's shell was reaped and its number is a stranger's; the build its shim recorded still runs."""
    stranger, _ = _build(tag)
    build, _ = _build(tag)
    wrapper = subprocess.Popen(["true"], start_new_session=True)
    wrapper.wait()
    wrapper.pid = stranger.pid
    row = process_tree.identity(build.pid)
    bst_run_wrapped.shutdown_build_group(wrapper, grace=0.3, rest=lambda: [row])
    assert build.wait(30) == -KILL
    with pytest.raises(subprocess.TimeoutExpired):  # a SIGKILL takes a moment to show
        stranger.wait(0.5)


@pytest.mark.parametrize("shim", ["passes it on", "ignores it"])
def test_a_build_gets_one_sigint_from_its_shim_or_from_us(tag, quick, monkeypatch, shim):
    """Two could coalesce or cost `bst` its summary; none, under a shell's `&`, and the build runs on for the grace."""
    build = "import signal, sys, time\nsignal.signal(2, lambda *_: sys.exit())\n[time.sleep(0.2) for _ in range(300)]"
    code = f"import signal, subprocess, sys, time\nsignal.signal(2, {'signal.SIG_IGN' if 'ign' in shim else 'lambda *_: None'})\n"
    code += f"one = subprocess.Popen([sys.executable, '-c', {build!r}], start_new_session=True)\n"
    code += "print(one.pid, flush=True); one.wait()"
    proc = bst_run_wrapped.start_build([sys.executable, "-c", code], env=tag["env"], stdout=subprocess.PIPE)
    bst, sent, killpg = int(proc.stdout.readline()), [], os.killpg
    rows = [process_tree.identity(proc.pid), process_tree.identity(bst)]
    monkeypatch.setattr(os, "killpg", lambda group, sig: sent.append((group, sig)) or killpg(group, sig))
    bst_run_wrapped.shutdown_build_group(proc, grace=0.3 if "passes" in shim else 30, rest=lambda: rows)
    assert (proc.pid, INT) in sent and ((bst, INT) in sent) == (shim == "ignores it")


def test_a_recorded_number_with_another_start_time_is_no_build(tag, quick):
    """The shim's record outlives its process: a stranger that has the number now is neither waited for nor signalled."""
    stranger, _ = _build(tag)
    pid, start = process_tree.identity(stranger.pid)
    wrapper = subprocess.Popen(["true"], start_new_session=True)
    assert bst_run_wrapped.shutdown_build_group(wrapper, grace=5, rest=lambda: [(pid, start - 1)]) is True
    assert process_tree.of_build(process_tree.scan(), None, [(pid, start - 1)]) == set()
    assert stranger.poll() is None


def test_a_wrappers_own_service_is_left_and_named(tmp_path):
    """Attack 7: what the wrapper put in its own session is the user's; what is still in the wrapper's session goes."""
    sleeper = f"{sys.executable} -c 'import signal, time; signal.signal(2, 1); signal.signal(15, 1); time.sleep(120)'"
    wrapper = f"#!/bin/sh\nKIND=mine setsid {sleeper} &\nKIND=beside {sleeper} &\nbst build core.bst\n"
    with Cell(tmp_path, wrapper=wrapper) as cell:
        cell.start()
        cell.built()
        time.sleep(0.5)  # both sleepers ignore signals by now
        cell.kill(INT)
        assert cell.wait() == 128 + INT
        left = capture_cells.until(lambda: len(found := capture_cells.tagged(cell.tag)) == 1 and found)
        (pid,) = left
        assert b"KIND=mine" in open(f"/proc/{pid}/environ", "rb").read()
        assert "left running what the wrapper started for itself:" in cell.said() and f"({pid})" in cell.said()


def test_the_kill_step_leaves_a_wrappers_own_service(tmp_path):
    """Attack 7 at the third Ctrl-C: `bst` ignores them all, and only it and the wrapper's session are killed."""
    sleeper = f"{sys.executable} -c 'import signal, time; signal.signal(2, 1); time.sleep(120)'"
    with Cell(tmp_path, mode="stubborn", wrapper=f"#!/bin/sh\nsetsid {sleeper} &\nbst build core.bst\n") as cell:
        cell.start()
        cell.built()
        time.sleep(0.5)
        cell.kill(INT, INT, INT, gap=1.5)
        assert cell.wait() == 128 + INT
        (pid,) = capture_cells.until(lambda: len(found := capture_cells.tagged(cell.tag)) <= 1 and (found or {0: ""}))
        assert "sending SIGKILL" in cell.said() and f"({pid})" in cell.said()


def test_every_build_a_wrapper_runs_finishes_its_stop(tmp_path):
    """Attack 8: the second `bst build` is passed through by its shim, and needs longer to stop than the first."""
    wrapper = "#!/bin/sh\n(while [ ! -e $CELL_MARK.core.bst ]; do sleep 0.05; done; exec bst build second.bst) &\n"
    wrapper += "bst build core.bst\n"
    slow = {"CELL_STOP_S_second": "3.5", "CELL_STOP_S_core": "0.1"}
    with Cell(tmp_path, wrapper=wrapper, **slow) as cell:
        cell.start()
        cell.built(".second.bst")
        cell.kill(INT)
        assert cell.wait() == 128 + INT
        assert (cell.ended("second.bst"), cell.ended("core.bst")) == ("stopped", "stopped")
        assert cell.left() == {}


def test_another_namespaces_proc_is_not_walked(tag, quick, monkeypatch, capsys):
    """Attack 13: /proc/self is not our pid, so its rows are other processes: only the build's group is signalled."""
    proc, casd = _build(tag)
    readlink = os.readlink
    monkeypatch.setattr(os, "readlink", lambda path, **at: "1" if path == "/proc/self" else readlink(path, **at))
    process_tree._proc_is_ours.cache_clear()
    try:
        read = process_tree.scan(), process_tree.identity(os.getpid())
        bst_run_wrapped.shutdown_build_group(proc, grace=0.3)
    finally:
        process_tree._proc_is_ours.cache_clear()
    assert read == ({}, None), "rows of a /proc that is not ours"
    assert proc.returncode == -KILL
    assert set(capture_cells.tagged(tag["tag"])) == {casd}
    assert "bga:" not in capsys.readouterr().err


#: Mounts `argv[1]` as libfuse does, through the set-uid helper, answers nothing, and says once it is there.
FUSE = """
import os, socket, subprocess, sys, time
ours, theirs = socket.socketpair()
env = {**os.environ, "_FUSE_COMMFD": str(theirs.fileno())}
subprocess.run(["fusermount3", "--", sys.argv[1]], env=env, pass_fds=[theirs.fileno()], check=True)
kept = socket.recv_fds(ours, 1, 1)[1]
print("up", flush=True)
time.sleep(100)
"""


def _mounted(where) -> bool:
    with open("/proc/self/mountinfo") as rows:
        return any(line.split()[4] == str(where).replace(" ", "\\040") for line in rows)


@pytest.mark.parametrize("says", [True, False], ids=["the kernel names the connection", "the command line does"])
def test_a_killed_fuse_server_leaves_no_mount_and_no_other_is_touched(tag, tmp_path, monkeypatch, says):
    """UX-3081: a `buildbox-fuse` that ignores SIGTERM is killed over its mount, and `rm -rf` of the cache then says busy."""
    if shutil.which("fusermount3") is None or not os.access("/dev/fuse", os.R_OK | os.W_OK):
        pytest.skip("no fusermount3, or no /dev/fuse this user may open")
    if not says:
        monkeypatch.setattr(process_tree, "CONNECTION", re.compile(rb"(?!)()"))
    points = [tmp_path / "a mount", tmp_path / "another"]
    for point in points:
        point.mkdir()
    pipes = {"stdout": subprocess.PIPE, "env": tag["env"]}
    servers = [subprocess.Popen([sys.executable, "-c", FUSE, str(point)], **pipes) for point in points]
    try:
        assert [proc.stdout.readline() for proc in servers] == [b"up\n"] * 2 and all(map(_mounted, points))
        member = process_tree.identity(servers[0].pid)
        assert process_tree.kill(lambda _rows: {member} if process_tree.alive(member) else set()) == {member}
        assert [_mounted(point) for point in points] == [False, True]
    finally:
        for proc, point in zip(servers, points):
            proc.kill()
            proc.wait()
            proc.stdout.close()
            subprocess.run(["fusermount3", "-u", "-z", "--", str(point)], stderr=subprocess.DEVNULL)


@pytest.mark.parametrize("refused", [False, True], ids=["as root", "as its user"])
def test_only_a_mount_without_a_server_is_unmounted(tmp_path, monkeypatch, refused):
    """`stat` answers from its cache on a dead one, so `statvfs` is asked."""
    calls, dead = [], []

    def statvfs(_point):
        if dead:
            if dead[0] is None:
                time.sleep(60)  # one who holds the connection and does not read it
            raise OSError(dead[0], "refused")

    helper = tmp_path / "fusermount3"
    helper.write_text(f'#!/bin/sh\necho "$@" > {tmp_path}/said\n')
    helper.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path), prepend=os.pathsep)
    monkeypatch.setattr(process_tree.os, "statvfs", statvfs)
    libc = types.SimpleNamespace(umount2=lambda *args: calls.append(args) or -int(refused))
    monkeypatch.setattr(process_tree, "LIBC", libc)
    monkeypatch.setattr(process_tree, "KILLED_S", 0.3)
    began = time.monotonic()
    for says in ([], [errno.EACCES], [None]):
        dead[:] = says
        process_tree._unmount([b"/m"])
    assert time.monotonic() - began < 20
    assert calls == []
    dead[:] = [errno.ENOTCONN]
    process_tree._unmount([b"/m"])
    assert calls == [(b"/m", process_tree.MNT_DETACH | process_tree.UMOUNT_NOFOLLOW)]
    assert (tmp_path / "said").exists() == refused
    assert not refused or (tmp_path / "said").read_text() == "-u -z -- /m\n"


def test_a_mount_another_covers_or_a_command_line_that_names_two_is_left(monkeypatch):
    """What is at the mount point then is not the killed server's, or nobody can say which of the two is."""
    rows = b"1 0 0:%d / %s rw - %s x rw\n"
    mounts = [(5, b"/a", b"fuse.x"), (6, b"/b", b"fuse"), (7, b"/a", b"tmpfs"), (8, b"/c", b"fuse")]
    files = {"/proc/self/mountinfo": b"".join(rows % row for row in mounts)}
    monkeypatch.setattr(process_tree, "open", lambda name, *_: io.BytesIO(files.get(name, b"")), raising=False)
    found = process_tree._fuse_mounts()
    assert found == {b"0:6": [b"/b"], b"0:8": [b"/c"]}
    monkeypatch.setattr(process_tree.os, "listdir", lambda _path: ["3"])
    monkeypatch.setattr(process_tree.os, "readlink", lambda _path: "/dev/fuse")
    for given, served in ([b"srv", b"/b", b"/c"], set()), ([b"srv", b"/c"], {b"/c"}):
        monkeypatch.setattr(process_tree, "words", lambda _pid, given=given: given)
        assert process_tree._served((9, 9), found) == served
    files["/proc/9/fdinfo/3"] = b"pos:\t0\nfuse_connection:\t6\n"
    assert process_tree._served((9, 9), found) == {b"/b"}


def test_one_continued_while_the_others_freeze_is_stopped_again(tag, monkeypatch):
    """By a stop of a capture inside this one, which continues its own shim: `kill` waited out its five seconds."""
    proc = subprocess.Popen(["sleep", "50"], env=tag["env"])
    member, halted, looks = process_tree.identity(proc.pid), process_tree._halted, []

    def looked(asked):
        looks.append(1)
        if len(looks) == 1:
            capture_cells.until(lambda: process_tree.state(member) == "T")
            os.kill(proc.pid, signal.SIGCONT)
        return halted(asked)

    def ours():  # a runner's other processes die all the time, and the step looks again after each
        rows, whole = scanned()
        return {pid: row for pid, row in rows.items() if pid == proc.pid}, whole

    scanned = process_tree._scanned
    monkeypatch.setattr(process_tree, "_scanned", ours)
    monkeypatch.setattr(process_tree, "_halted", looked)
    began = time.monotonic()
    assert process_tree.kill(lambda _rows: {member} if process_tree.alive(member) else set()) == {member}
    assert proc.wait(10) == -KILL and time.monotonic() - began < process_tree.ROUNDS_S / 2


def _row(state="S", ppid=1, start=1):
    return process_tree.Row(ppid, 9, state, 1, start, "x")


def test_what_shares_our_session_under_a_wrapper_is_ended_as_ours(tag):
    """Attack 7's third set: a helper of bga's own is neither the wrapper's session nor its build."""
    code = """
import subprocess, sys
from tools import capture_owner as c
def body():
    c.current().wrapper = subprocess.Popen(["true"], start_new_session=True)
    subprocess.Popen([sys.executable, "-c", "import time; time.sleep(100)"])
    raise RuntimeError("no signal")
sys.exit(c.entry(body, process=True))"""
    done = subprocess.run([sys.executable, "-c", code], env=tag["env"], stderr=subprocess.PIPE, text=True, timeout=60)
    assert "bga: ended what the capture had left running: " in done.stderr and "for itself" not in done.stderr
    assert capture_cells.free_of(tag["tag"]) == {}


def test_a_build_its_wrapper_left_running_is_ended_as_a_build(tmp_path):
    """The wrapper went before its second `bst`, whose record went with the scratch: the sweep still knows it is no service."""
    wrapper = "#!/bin/sh\nbst build core.bst\nsetsid bst build two.bst &\nwhile [ ! -e $CELL_MARK.two.bst ]; do sleep 0.05; done\n"
    with Cell(tmp_path, wrapper=wrapper, patch='hit(t, "_dump_report", 15)', CELL_SECONDS_core="0.1") as cell:
        cell.start()
        assert cell.wait() == 128 + TERM
        assert cell.left() == {} and "for itself" not in cell.said()


def test_what_a_dead_build_left_with_no_environment_is_still_its_own(tag, tmp_path):
    """A sandbox's processes have a cleared one, so only their session, the recorded number, says whose they are."""
    bst = tmp_path / "bst"
    bst.write_text("#!/bin/sh\nenv -i sleep 60 >/dev/null 2>&1 &\necho $! > left\nsleep 0.3\n")
    bst.chmod(0o755)
    code = f"""
import os, sys
from tools import bst_run_wrapped, capture_owner, process_tree
owner = capture_owner.Owner()
capture_owner.current = lambda: owner
process_tree.adopt_orphans(True)
env = {{**os.environ, "PATH": {str(tmp_path)!r} + ":" + os.environ["PATH"]}}
bst_run_wrapped.run_wrapper_command({str(tmp_path)!r}, ["sh", "-c", "bst build x.bst; exit 0"], {str(tmp_path / "log")!r}, env=env)
left = int(open({str(tmp_path / "left")!r}).read())
print(left in {{pid for pid, _start in owner.left(process_tree.scan())}})
os.kill(left, 9)
"""
    assert _run(tag, code) == "True\n"


def test_a_build_recorded_after_the_wrapper_left_is_ended_as_a_build(tmp_path):
    """Its record comes after the last read of them: its environment says whose it is."""
    late = "while [ ! -e $CELL_MARK.poolstop ]; do sleep 0.05; done; exec bst build late.bst"
    waits = """
stop_ = lifecycle.Pool.stop
def stop_and_wait(self):
    got = stop_(self)
    while not os.path.exists(mark + ".late.bst"): time.sleep(0.01)
    return got
lifecycle.Pool.stop = stop_and_wait
hit(t, "_dump_report", 15)
"""
    wrapper = f"#!/bin/sh\nsetsid sh -c '{late}' &\nbst build core.bst\n"
    with Cell(tmp_path, wrapper=wrapper, patch=waits, CELL_SECONDS_core="0.1") as cell:
        cell.start()
        assert cell.wait() == 128 + TERM
        assert cell.left() == {} and "for itself" not in cell.said()


@pytest.mark.parametrize(
    "scans",
    [
        [({5: _row()}, True), ({}, True), ({}, True)],
        # one found, then a scan during which a new one lived and died: its child was forked behind it
        [({5: _row()}, True), ({5: _row("T"), 6: _row("Z")}, True), ({5: _row("T"), 7: _row()}, True)],
        # the same, its zombie gone before it was read
        [({5: _row()}, True), ({5: _row("T")}, False), ({5: _row("T"), 7: _row()}, True)],
    ],
    ids=["gone", "died unseen", "unread"],
)
def test_the_freeze_ends_only_after_a_scan_nothing_forked_behind(monkeypatch, scans):
    """Attack 14: finding nothing new proves it only when all found were halted and none came and went meanwhile."""
    sent, last = [], scans[-1]
    monkeypatch.setattr(process_tree, "_scanned", lambda: scans.pop(0) if scans else last)
    monkeypatch.setattr(process_tree, "_halted", lambda _member: True)
    monkeypatch.setattr(process_tree, "send", lambda member, sig: sent.append((member[0], sig)) or True)
    expected = {5} | set(last[0])
    process_tree.kill(lambda rows: process_tree.living(rows, rows))
    assert {pid for pid, sig in sent if sig == KILL} == expected


def test_the_freeze_waits_for_each_one_to_be_seen_halted(monkeypatch):
    """Attack 14: a stop that has not taken effect is no stop: the scan after it may miss a child."""
    halted, scans = [False, False, True], []
    monkeypatch.setattr(process_tree, "_scanned", lambda: scans.append(len(halted)) or ({5: _row()}, True))
    monkeypatch.setattr(process_tree, "_halted", lambda _member: halted.pop(0) if halted else True)
    monkeypatch.setattr(process_tree, "send", lambda *_: True)
    process_tree.kill(lambda rows: process_tree.living(rows, rows))
    assert scans[-1] == 0


def test_a_process_is_halted_when_none_of_its_threads_can_fork(tag):
    """Attacks 14, 16: every thread counts, not the first alone; a vfork's parent in D, its child stopped, forks no more."""
    code = """
import os, signal, subprocess, sys, time
from tools import process_tree as pt
def ready(proc): return pt.identity(int(proc.stdout.readline()))
def halted(member, seconds=30):
    end = time.monotonic() + seconds
    while not (done := pt._halted(member)) and time.monotonic() < end: time.sleep(0.01)
    return done
start = lambda text: subprocess.Popen([sys.executable, "-c", text], stdout=subprocess.PIPE)
threads = ready(start("import ctypes, os, threading, time\\nthreading.Thread(target=time.sleep, args=(60,)).start()\\n"
                      "print(os.getpid(), flush=True)\\nctypes.CDLL(None).syscall(SYS_EXIT, 0)"))
while pt.scan()[threads[0]].state != "Z": time.sleep(0.01)
print(pt._halted(threads), pt.send(threads, signal.SIGSTOP) and halted(threads))
vfork = ready(start("import ctypes, os, signal\\nlibc = ctypes.PyDLL(None)\\nprint(os.getpid(), flush=True)\\n"
                    "libc.vfork() or os.kill(os.getpid(), signal.SIGSTOP)"))
while not [row for row in pt.scan().values() if row.ppid == vfork[0]]: time.sleep(0.01)
pt.send(vfork, signal.SIGSTOP)
print(halted(vfork), row.state if (row := pt.scan().get(vfork[0])) else "gone")
for member in (threads, vfork, *((pid, row.start) for pid, row in pt.scan().items() if row.ppid == vfork[0])):
    pt.send(member, signal.SIGKILL)
""".replace("SYS_EXIT", str(SYS_EXIT))
    assert _run(tag, code) == "False True\nTrue D\n"


def test_a_chain_that_hops_sessions_does_not_escape(tag):
    """Attack 14, live: a child that forks, exits and calls setsid every 5 ms, at most 600 forks a run."""
    code = """
import os, subprocess, sys, time
from tools import process_tree as pt
chain = '''
import os, signal, time
signal.signal(2, 1); signal.signal(15, 1)
if os.fork() == 0:
    for _ in range(600):
        if os.fork(): os._exit(0)
        os.setsid(); time.sleep(0.005)
    os._exit(0)
time.sleep(60)'''
me = os.getpid()
pt.adopt_orphans(True)
def ours(rows): return pt.living(rows, pt.below(rows, me))
for _ in range(6):
    leader = subprocess.Popen([sys.executable, "-c", chain], start_new_session=True)
    time.sleep(0.25)
    pt.kill(ours)
    leader.wait()
    end = time.monotonic() + 1  # dying takes a moment, a hop is 5 ms
    while (left := ours(pt.scan())) and time.monotonic() < end: time.sleep(0.02)
    print(len(left))
    while True:
        try: os.waitpid(-1, os.WNOHANG)[0] or time.sleep(0.01)
        except ChildProcessError: break
"""
    assert _run(tag, code).split() == ["0"] * 6


def test_the_stop_reaps_what_it_adopted_and_nothing_else(tag):
    """Attack 15: 200 double forks under one build; a child of our own keeps its status for its own waiter."""
    code = """
import os, subprocess, sys, time
from tools import process_tree as pt
pt.adopt_orphans(True)
own = pt.started(subprocess.Popen, [sys.executable, "-c", "raise SystemExit(7)"], start_new_session=True)
beside = subprocess.Popen([sys.executable, "-c", "raise SystemExit(8)"])
forks = '''
import os
for _ in range(200):
    if (one := os.fork()) == 0:
        os.fork(); os._exit(0)
    os.waitpid(one, 0)'''
build = pt.started(subprocess.Popen, [sys.executable, "-c", forks], start_new_session=True)
def zombies(): return {pid for pid, row in pt.scan().items() if row.ppid == os.getpid() and row.dead}
end = time.monotonic() + 60
while len(zombies()) < 203 and time.monotonic() < end: time.sleep(0.05)
before = len(zombies())
pt.reap()
print(before, len(zombies()), own.wait(), beside.wait(), build.wait())
"""
    assert _run(tag, code) == "203 3 7 8 0\n"


def test_the_stops_own_waits_reap(tag):
    """Attack 15, in the stop: orphans that end while `bst` stops are gone before it has."""
    code = """
import os, signal, subprocess, sys
from tools import bst_run_wrapped as w, capture_owner as c, process_tree as pt
build = '''
import os, signal, time
def stop(*_):
    for _ in range(50):
        if (one := os.fork()) == 0:
            os.fork(); os._exit(0)
        os.waitpid(one, 0)
    time.sleep(1.5); os._exit(0)
signal.signal(2, stop); print(flush=True); [time.sleep(0.2) for _ in range(300)]'''
def body():
    proc = w.start_build([sys.executable, "-c", build], stdout=subprocess.PIPE)
    proc.stdout.readline()
    w.shutdown_build_group(proc)
    print(len([1 for row in pt.scan().values() if row.ppid == os.getpid() and row.dead]))
sys.exit(c.entry(body, process=True))"""
    assert _run(tag, code) == "0\n"


def test_a_process_whose_main_thread_left_is_ended_too(tag, quick):
    """Attack 16: it reads as state Z, and its other thread runs on."""
    code = f"""
import ctypes, os, signal, sys, threading, time
for sig in (2, 15): signal.signal(sig, signal.SIG_IGN)
def on():
    while open("/proc/self/stat").read().rpartition(")")[2].split()[0] != "Z": time.sleep(0.01)
    print(os.getpid(), flush=True); time.sleep(120)
threading.Thread(target=on).start()
ctypes.CDLL(None).syscall({SYS_EXIT}, 0)
"""
    # in the build's session, and not in its group
    launch = f"import os, subprocess, sys, time\nsubprocess.Popen([sys.executable, '-c', {code!r}], process_group=0)\n"
    launch += "import signal; signal.signal(2, 1); signal.signal(15, 1); time.sleep(120)"
    proc = bst_run_wrapped.start_build([sys.executable, "-c", launch], env=tag["env"], stdout=subprocess.PIPE)
    member = process_tree.identity(int(proc.stdout.readline()))  # its environment went with its main thread
    try:
        assert member is not None and process_tree.scan()[member[0]].state == "Z"
        bst_run_wrapped.shutdown_build_group(proc, grace=0.3)
        capture_cells.until(lambda: not process_tree.alive(member), 5)
    finally:
        process_tree.send(member, KILL)
    assert capture_cells.free_of(tag["tag"]) == {}


@pytest.mark.parametrize("sig", [INT, TERM])
def test_a_signal_as_the_keeper_starts_still_ends_with_a_byte_on_d(tag, sig):
    """UX-2234: without `start_build`'s mask it kills the keeper's Python before its own block, and D reads EOF."""
    reader, writer = os.pipe()
    proc = bst_run_wrapped.start_build(
        [sys.executable, "-c", "import time; time.sleep(120)"], (keeper.spawn_argv, writer), env=tag["env"]
    )
    proc.send_signal(sig)
    try:
        assert proc.wait(60) is not None
        assert select.select([reader], [], [], 30)[0] and len(os.read(reader, 1)) == 1
    finally:
        os.close(reader)
    assert capture_cells.free_of(tag["tag"]) == {}


def test_a_signal_the_keepers_start_held_back_leaves_no_build(tag, quick, monkeypatch):
    """No owner: the signal `start_build` held back raises as it lets go, before its caller has a `proc` to stop."""
    kept, started = bst_run_wrapped._Kept, []

    def signalled(*args, **kwargs):
        started.append(kept(*args, **kwargs))
        signal.pthread_kill(threading.main_thread().ident, INT)
        return started[0]

    monkeypatch.setattr(bst_run_wrapped, "_Kept", signalled)
    monkeypatch.setenv(bst_run_wrapped.SIGINT_GRACE_ENV, "5")
    reader, writer = os.pipe()
    try:
        with pytest.raises(KeyboardInterrupt):
            bst_run_wrapped.start_build(
                [sys.executable, "-c", "import time; time.sleep(120)"], (keeper.spawn_argv, writer), env=tag["env"]
            )
    finally:
        os.close(reader)
    assert started[0].returncode is not None
    assert capture_cells.free_of(tag["tag"]) == {}


def test_an_unreadable_proc_is_not_read_as_gone(monkeypatch):
    """No free descriptor: the pid may well run, so a stop goes on waiting for it."""

    def refused(*_args, **_kwargs):
        raise OSError(errno.EMFILE, "Too many open files")

    member = process_tree.identity(os.getpid())
    monkeypatch.setattr("builtins.open", refused)
    assert process_tree.alive(member)


def test_the_mark_names_a_bst_by_its_pid_whatever_its_script_is_called():
    """Nix runs `.bst-wrapped`, `python -m buildstream` names no `bst`: an exec keeps the pid, a child has another."""
    code = "import os, subprocess, sys; os.environ['M'] = f'/dir:{os.getpid()}'\n"
    code += "os.execvp('sh', ['sh', '-c', 'sleep 60 & echo $!; wait'])"
    with subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, start_new_session=True) as proc:
        child = int(proc.stdout.readline())
        assert process_tree.carries(proc.pid, "/shim/bst", "M=/dir")
        assert not process_tree.carries(child, "/shim/bst", "M=/dir")
        os.killpg(proc.pid, KILL)


def test_a_daemon_of_the_users_that_bst_started_is_left(tmp_path, monkeypatch):
    """A `gpg-agent` has the mark `bst` was given in its environment, and is no `bst`: it stays, as under a direct one."""
    daemon = """
if verb == "build" and os.fork() == 0:
    os.setsid()
    if os.fork():
        os._exit(0)
    for fd in (0, 1, 2):
        os.dup2(os.open(os.devnull, os.O_RDWR), fd)
    with open(mark + ".daemon", "w") as handle:
        handle.write(str(os.getpid()))
    os.execvp("tail", ["user-daemon", "-f", sys.argv[0]])  # a word that ends in /bst makes it no `bst`
"""
    fake = capture_cells.FAKE_BST.replace("name = sys.argv[-1]\n", daemon + "name = sys.argv[-1]\n", 1)
    monkeypatch.setattr(capture_cells, "FAKE_BST", fake)
    with Cell(tmp_path, wrapper="#!/bin/bash\nbst build core.bst\n") as cell:
        cell.start()
        cell.built()
        cell.built(".daemon")
        time.sleep(0.3)  # past its exec
        pid = int(open(f"{cell.mark}.daemon").read())
        cell.kill(INT)
        assert cell.wait() == 128 + INT
        assert set(cell.left()) == {pid}
        os.kill(pid, 9)
