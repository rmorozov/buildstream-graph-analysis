"""UX-1821: a holder reaped between its `kill(pid, 0)` and its `/proc/<pid>/stat` read is gone, not alive.
`_is_zombie` read the stat's ENOENT as "not a zombie"; it now asks the kernel once more, through its own `/proc`."""

import errno
import io
import os
import signal
import subprocess
import sys
import textwrap
import time

import pytest

from tests.jobserver_harness import Harness
from tools.jobserver import audit


def _answers(monkeypatch, errno_or_none):
    def kill(pid, sig):
        if errno_or_none is not None:
            raise OSError(errno_or_none, "scripted")

    monkeypatch.setattr(audit.os, "kill", kill)


def _stat_gone(monkeypatch):
    real = open

    def opener(path, *args, **kwargs):
        if str(path).startswith("/proc/") and str(path).endswith("/stat"):
            raise FileNotFoundError(errno.ENOENT, "reaped", path)
        return real(path, *args, **kwargs)

    monkeypatch.setattr("builtins.open", opener)


@pytest.mark.parametrize(
    ("second_kill", "gone"),
    [(errno.ESRCH, True), (None, False), (errno.EPERM, False)],
    ids=["esrch-gone", "answers-alive", "eperm-cannot-tell"],
)
def test_a_stat_gone_since_the_kill_is_gone_only_when_the_pid_no_longer_answers(monkeypatch, second_kill, gone):
    _stat_gone(monkeypatch)
    _answers(monkeypatch, second_kill)
    assert audit._is_zombie(4242) is gone


def test_a_proc_that_is_not_this_processs_vouches_nothing(monkeypatch):
    """A foreign `/proc` names a zombie at the pid of a live host holder: the stat is not read."""
    real_link, real_open = os.readlink, open
    monkeypatch.setattr(audit.os, "readlink", lambda path, *a: "1" if path == "/proc/self" else real_link(path, *a))
    stat = io.StringIO("4242 (sh) Z 1 1 0 0")
    monkeypatch.setattr(
        "builtins.open",
        lambda path, *a, **k: stat if str(path) == "/proc/4242/stat" else real_open(path, *a, **k),
    )
    assert audit._is_zombie(4242) is False
    monkeypatch.setattr(audit.os, "readlink", real_link)  # this process's own /proc: the same stat reads `Z`
    assert audit._is_zombie(4242) is True


def test_a_zombie_holder_reaped_during_its_stat_open_is_judged_gone(tmp_path, monkeypatch):
    """Seed 1009's schedule, scripted: the stat open parks, the holder is reaped there, the open finds nothing."""
    harness = Harness(tmp_path, monkeypatch, solo=True, ceiling=10)
    holder = harness.spawn()
    harness.take(holder, 1)
    harness.acquire(holder)
    harness.kill(holder)  # a zombie: its pid still answers `kill(pid, 0)`
    reaped = []

    def fault(actor):
        stat = f"/proc/{holder.pid}/stat"
        if actor.site == "open" and actor.info.get("path") == stat and actor.inside("_is_zombie") and not reaped:
            reaped.append(harness.reap(holder))
        return None

    harness.stop(fault=fault)
    assert reaped, "the stop never parked at the zombie holder's stat open"
    assert harness.violations == []


def test_a_zombies_pid_reused_before_the_second_kill_is_not_judged_alive(tmp_path, monkeypatch):
    """UX-2671, seed 511's schedule: reaped at its stat's open, and a new process, dead too, has the pid at the second
    kill: "cannot tell" for this look, and no zombie the audit saw."""
    harness = Harness(tmp_path, monkeypatch, solo=True, ceiling=10)
    holder = harness.spawn()
    harness.take(holder, 1)
    harness.acquire(holder)
    harness.kill(holder)
    reused = []

    def fault(actor):
        stat = f"/proc/{holder.pid}/stat"
        if actor.site == "open" and actor.info.get("path") == stat and actor.inside("_is_zombie") and not reused:
            harness.reap(holder)
        elif actor.site == "kill" and actor.inside("_is_zombie") and not reused:
            reused.append(harness.spawn(pid=holder.pid))
            harness.kill(reused[0])
        return None

    harness.stop(fault=fault)
    assert reused, "the stop never asked twice"
    assert harness.violations == []


def test_a_zombie_still_there_at_the_second_kill_is_judged_alive_wrongly(tmp_path, monkeypatch):
    """The walk's check keeps its teeth: the same process answers both kills, its stat lost by the product."""
    harness = Harness(tmp_path, monkeypatch, solo=True, ceiling=10)
    holder = harness.spawn()
    harness.take(holder, 1)
    harness.acquire(holder)
    harness.kill(holder)
    real = harness._proc
    lost = lambda path: real("/proc/0/stat") if str(path) == f"/proc/{holder.pid}/stat" else real(path)
    monkeypatch.setattr(harness, "_proc", lost)
    with pytest.raises(AssertionError, match="judged alive"):
        harness.stop()
    monkeypatch.setattr(harness, "_proc", real)
    harness.violations.clear()
    harness.finish(harness.stopper)  # parked in its teardown guard, it reds a later file's search for one


_FOREIGN = textwrap.dedent(
    """
    import os, sys
    sys.path.insert(0, sys.argv[1])
    from tools.jobserver import audit
    pid = int(sys.argv[2])
    os.kill(pid, 0)
    state = open(f"/proc/{pid}/stat").read().rpartition(")")[2].split()[0]
    print("RESULT", state, audit._holder_is_gone(pid), flush=True)
    """
)


def _wait_for(path, text, seconds=10):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if text in path.read_text():
            return
        time.sleep(0.05)
    raise AssertionError(f"{text!r} never reached {path}")


@pytest.mark.skipif(os.geteuid() != 0, reason="a forced pid and a foreign /proc need root, unshare and nsenter")
def test_a_zombie_in_another_pid_namespaces_proc_does_not_judge_the_live_holder_gone(tmp_path):
    """The auditor's `/proc` is another namespace's, where pid P is a zombie; host pid P is a live holder."""
    last = "/proc/sys/kernel/ns_last_pid"
    script = tmp_path / "foreign.py"
    script.write_text(_FOREIGN)
    zombie = tmp_path / "zombie.py"
    zombie.write_text(
        "import os, sys, time\n"
        "open('/proc/sys/kernel/ns_last_pid', 'w').write(str(int(sys.argv[1]) - 1))\n"
        "if os.fork() == 0:\n    os._exit(0)\n"
        "print('ready', flush=True)\ntime.sleep(600)\n"
    )
    out = tmp_path / "zombie.out"
    holder = namespace = None
    with open(last) as handle:
        was = handle.read()
    try:
        want = int(was) + 60
        with open(last, "w") as handle:
            handle.write(str(want - 1))
        holder = subprocess.Popen(["sleep", "600"])
        if holder.pid != want:
            pytest.skip("another process took the forced pid")
        with open(out, "w") as sink:
            namespace = subprocess.Popen(
                ["unshare", "--pid", "--fork", "--mount-proc", sys.executable, str(zombie), str(want)],
                stdout=sink,
                start_new_session=True,
            )
            _wait_for(out, "ready")
            init = subprocess.check_output(["pgrep", "-P", str(namespace.pid)], text=True).split()[0]
            run = subprocess.run(
                [
                    "unshare", "-m", "sh", "-c",
                    f"nsenter --pid=/proc/{init}/ns/pid -- mount -t proc proc /proc"
                    f" && {sys.executable} -I {script} {os.getcwd()} {want}",
                ],
                capture_output=True, text=True, timeout=60,
            )  # fmt: skip
        assert "RESULT Z False" in run.stdout, run.stdout + run.stderr
    finally:
        if namespace is not None:
            os.killpg(namespace.pid, signal.SIGKILL)  # a pid namespace's init ignores SIGTERM from outside
            namespace.wait()
        if holder is not None:
            holder.kill()
            holder.wait()
        with open(last, "w") as handle:
            handle.write(was)
