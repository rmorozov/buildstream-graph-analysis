"""UX-1451: every bwrap sandbox runs `--unshare-pid`, so a wrapper's
ledger pid is a pid of its own namespace; the host's `kill(pid, 0)`
read it as some other process or none. The audit now judges a holder
by its sandbox invocation and its namespace: a live holder keeps its
tokens whether or not its ns pid exists on the host, and one SIGKILLed
inside a running sandbox, or a whole sandbox killed, is refilled once.
Real wrapper, real FIFO, a real pid namespace from `unshare -p -f`.
"""

import array
import collections
import fcntl
import json
import os
import pathlib
import shutil
import signal
import subprocess
import termios
import time
import types

import pytest

from tests import jobserver_harness
from tools.jobserver import _io, controller
from tools.jobserver import audit as audit_mod
from tools.jobserver import broker as broker_mod

REPO = pathlib.Path(__file__).resolve().parents[2]
WRAPPERS = REPO / "tools/jobserver/client/wrappers"
POOL = 3
NO_PIDNS = "unshare cannot make a pid namespace on this host"


def _unshare():
    if not shutil.which("unshare"):
        return None
    for argv in (["unshare", "-p", "-f"], ["unshare", "-r", "-p", "-f"]):
        if subprocess.run([*argv, "true"], capture_output=True, check=False).returncode == 0:
            return argv
    return None


UNSHARE = _unshare()
pytestmark = [pytest.mark.timeout(60), pytest.mark.usefixtures("pipes_let_go")]
needs_pidns = pytest.mark.skipif(UNSHARE is None, reason=NO_PIDNS)


def _readable(fd):
    buf = array.array("i", [0])
    fcntl.ioctl(fd, termios.FIONREAD, buf, True)
    return buf[0]


def _rows(ledger, event):
    if not ledger.exists():
        return []
    return [
        row for row in map(json.loads, filter(str.strip, ledger.read_text().splitlines())) if row.get("event") == event
    ]


def _sandbox(tmp_path, burn, auditor):
    """One sandbox: the shim's own pid execs into `unshare`, as it execs
    into bwrap; inside, `burn` pids go by, then the wrapper holds every
    token while pid 1 outlives it. The auditor is built first, as the
    capture builds it before any sandbox starts."""
    fifo = tmp_path / "jobserver"
    os.mkfifo(fifo)
    fd = os.open(fifo, os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, b"+" * POOL)
    marker = tmp_path / "started"
    tool = tmp_path / "bin" / "ld.lld"
    tool.parent.mkdir()
    tool.write_text(f'#!/bin/sh\ncase "$1" in --help) exit 0 ;; esac\n: > "{marker}"\nsleep 30\n')
    tool.chmod(0o755)
    ledger = tmp_path / "ledger.jsonl"
    audit = _auditor(auditor, tmp_path, fd, ledger)
    env = {
        **os.environ,
        "PATH": f"{tool.parent}{os.pathsep}{os.environ['PATH']}",
        "MAKEFLAGS": f"--jobserver-auth=fifo:{fifo}",
        "BST_TRACE_WRAPPER_CAP": str(POOL),
        "BST_TRACE_JOBSERVER_LEDGER": str(ledger),
        "BGA_WRAPPER_ACQUIRE_MS": "2000",
        "BST_TRACE_ELEMENT": "a.bst",
    }
    inner = f'i=0; while [ $i -lt {burn} ]; do true & i=$((i+1)); done; wait; sh {WRAPPERS / "ld.lld"} & sleep 30'
    outer = 'BST_TRACE_INVOCATION=$$; export BST_TRACE_INVOCATION; exec "$@"'
    proc = subprocess.Popen(["sh", "-c", outer, "shim", *UNSHARE, "sh", "-c", inner], env=env, start_new_session=True)
    for _ in range(500):
        if marker.exists() and _rows(ledger, "acquire"):
            break
        time.sleep(0.02)
    else:
        os.killpg(proc.pid, signal.SIGKILL)
        pytest.fail("the wrapper never acquired")
    assert _readable(fd) == 0, "every token is held while the tool runs"
    return proc, fd, ledger, audit


def _host_pid(row):
    """The host pid of the holder a namespaced ledger row names."""
    for entry in filter(str.isdigit, os.listdir("/proc")):
        try:
            if os.readlink(f"/proc/{entry}/ns/pid") != row["pidns"]:
                continue
            status = pathlib.Path(f"/proc/{entry}/status").read_text()
        except OSError:
            continue
        nspid = next(line for line in status.splitlines() if line.startswith("NSpid:"))
        if int(nspid.split()[-1]) == row["pid"]:
            return int(entry)
    raise AssertionError(f"no host process holds {row}")


def _auditor(kind, tmp_path, fd, ledger):
    if kind == "controller":
        paths = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem")}
        pc = controller.PoolController(fd, POOL + 1, capacity=10**6, ledger_path=str(ledger), psi_paths=paths)
        return pc.audit_leaks
    # The wrapper's FIFO is the element's proxy, as under a real broker; the vault is apart.
    vault_r, vault_w = os.pipe()
    os.set_blocking(vault_r, False)
    broker = broker_mod.Broker(vault_r, {"a.bst": fd}, {"a.bst": 0}, ledger_path=str(ledger))
    broker.note_running("a.bst")
    broker.granted["a.bst"] = POOL
    return lambda: broker._audit_wrapper_leaks({})


def _end(proc):
    os.killpg(proc.pid, signal.SIGKILL)
    proc.wait(timeout=10)


AUDITORS = ["controller", "broker"]


@needs_pidns
@pytest.mark.parametrize("auditor", AUDITORS)
@pytest.mark.parametrize("burn", [0, 400], ids=["ns-pid-on-host", "ns-pid-off-host"])
def test_a_live_namespaced_holder_keeps_its_tokens(tmp_path, auditor, burn):
    proc, fd, ledger, audit = _sandbox(tmp_path, burn, auditor)
    row = _rows(ledger, "acquire")[0]
    assert row["inv"] == str(proc.pid) and row["pidns"] != os.readlink("/proc/self/ns/pid")
    for _ in range(3):
        audit()
    assert _readable(fd) == 0, "a live holder was refilled"
    assert _rows(ledger, "leaked") == []
    _end(proc)
    os.close(fd)


@needs_pidns
@pytest.mark.parametrize("auditor", AUDITORS)
def test_a_holder_killed_inside_a_running_sandbox_is_refilled_once(tmp_path, auditor):
    proc, fd, ledger, audit = _sandbox(tmp_path, 400, auditor)
    os.kill(_host_pid(_rows(ledger, "acquire")[0]), signal.SIGKILL)
    time.sleep(0.2)
    for _ in range(3):
        audit()
    assert _readable(fd) == POOL
    assert len(_rows(ledger, "leaked")) == 1
    assert proc.poll() is None, "the sandbox itself is still running"
    _end(proc)
    os.close(fd)


@needs_pidns
@pytest.mark.parametrize("auditor", AUDITORS)
def test_a_killed_sandbox_is_refilled_once(tmp_path, auditor):
    """With the namespace emptied, nothing in /proc speaks for it: the invocation must."""
    proc, fd, ledger, audit = _sandbox(tmp_path, 400, auditor)
    pidns = _rows(ledger, "acquire")[0]["pidns"]
    _end(proc)
    for _ in range(250):
        if pidns not in audit_mod._pid_namespace_members()[0]:
            break
        time.sleep(0.02)
    else:
        pytest.fail("the namespace outlived its sandbox")
    for _ in range(3):
        audit()
    assert _readable(fd) == POOL
    assert len(_rows(ledger, "leaked")) == 1
    os.close(fd)


def _row(event, pid, inv="", pidns=""):
    return {"event": event, "tool": "ld.lld", "pid": pid, "tokens": 1, "t": 0.0, "inv": inv, "pidns": pidns}


def test_two_sandboxes_with_one_ns_pid_are_two_holders(tmp_path):
    """Each sandbox numbers from 1: a release in one closes nothing in the other."""
    ledger = tmp_path / "ledger.jsonl"
    rows = [
        _row("acquire", 5, "100", "pid:[1]"),
        _row("acquire", 5, "200", "pid:[2]"),
        _row("release", 5, "100", "pid:[1]"),
    ]
    ledger.write_text("".join(json.dumps(row) + "\n" for row in rows))
    assert list(audit_mod._outstanding_wrapper_holders(str(ledger))) == [(5, "200", "pid:[2]")]


def test_a_sandbox_without_readlink_is_judged_by_its_invocation(tmp_path):
    """A staged sandbox has no coreutils: no namespace, so the invocation decides."""
    sandbox = subprocess.Popen(["sleep", "30"])
    dead = subprocess.Popen(["true"])
    dead.wait()
    assert audit_mod._holder_is_gone(dead.pid, str(sandbox.pid)) is False, "the sandbox lives: cannot tell"
    sandbox.kill()
    sandbox.wait()
    assert audit_mod._holder_is_gone(os.getpid(), str(sandbox.pid)) is True, (
        "the sandbox is gone, whatever pid it named"
    )


def _fake_proc(tmp_path, entries):
    """A /proc with `self` at depth 1 and `{pid: (ns, nspid)}` one namespace down."""
    proc = tmp_path / "proc"
    (proc / "self").mkdir(parents=True)
    (proc / "self" / "status").write_text("State:\tR\nNSpid:\t100\n")
    (proc / "self" / "fdinfo").symlink_to("/proc/self/fdinfo")
    mounted = jobserver_harness.mount_id(proc)
    (proc / "self" / "mountinfo").write_text(f"{mounted} 1 0:1 / /proc rw - proc proc rw\n")
    for pid, (ns, nspid) in entries.items():
        (proc / str(pid) / "ns").mkdir(parents=True)
        (proc / str(pid) / "ns" / "pid").symlink_to(ns)
        (proc / str(pid) / "status").write_text(f"State:\tS\nNSpid:\t{200 + nspid}\t{nspid}\n")
    return proc


@pytest.mark.parametrize("hidden", [False, True], ids=["complete", "holder-unreadable"])
def test_a_namespace_seen_in_part_cannot_prove_a_holder_dead(tmp_path, monkeypatch, hidden):
    """pid 1 of the sandbox readable, the holder's status not: unknown, not gone."""
    sandbox = subprocess.Popen(["sleep", "30"])
    proc = _fake_proc(tmp_path, {201: ("pid:[999]", 1), 205: ("pid:[999]", 5)})
    real_open = open

    def guarded(path, *args, **kwargs):
        if str(path).endswith("/205/status"):
            raise PermissionError(13, "Permission denied")
        return real_open(path, *args, **kwargs)

    if hidden:
        jobserver_harness.patch_actors(monkeypatch, "open", guarded)
    else:
        (proc / "205" / "status").unlink()
        (proc / "205" / "ns" / "pid").unlink()
        (proc / "205" / "ns").rmdir()
        (proc / "205").rmdir()
    table = audit_mod._pid_namespace_members(str(proc))
    try:
        assert audit_mod._holder_is_gone(5, str(sandbox.pid), "pid:[999]", table) is (not hidden)
    finally:
        sandbox.kill()
        sandbox.wait()


def _two_sandbox_broker(tmp_path):
    ledger = tmp_path / "ledger.jsonl"
    path, vault, _ = _io.open_jobserver(4, str(tmp_path))
    proxies = _io.create_jobserver_proxies(str(tmp_path / "px"), {"a.bst": "make", "b.bst": "make"})
    broker = broker_mod.Broker(vault, proxies, {"a.bst": 1, "b.bst": 2}, ledger_path=str(ledger))
    for element, grant in (("a.bst", 1), ("b.bst", 2)):
        broker.note_running(element)
        os.write(proxies[element], b"+" * grant)
        broker.granted[element] = grant
    os.read(proxies["a.bst"], 1)  # A's holder, pid 5 of its own namespace, takes A's token and dies
    return broker, proxies, ledger


@pytest.mark.parametrize("pidns", ["pid:[999]", ""], ids=["own-ns", "no-readlink"])
@pytest.mark.parametrize("stamped", [True, False], ids=["row-names-a", "row-names-nothing"])
def test_a_dead_holder_is_refunded_to_its_own_sandbox_or_not_at_all(tmp_path, stamped, pidns):
    """B's pid 5 is the latest the trace map saw; A's dead pid 5 must never pay B."""
    broker, proxies, ledger = _two_sandbox_broker(tmp_path)
    gone = subprocess.Popen(["true"])
    gone.wait()
    row = {"event": "acquire", "tool": "ld.lld", "pid": 5, "tokens": 1, "t": 0.0}
    row |= {"inv": str(gone.pid), "pidns": pidns} | ({"element": "a.bst"} if stamped else {})
    ledger.write_text(json.dumps(row) + "\n")
    broker._audit_wrapper_leaks({5: "b.bst"})
    assert _io._readable_tokens(proxies["b.bst"]) == 2, "B holds no more than it was granted"
    assert _io._readable_tokens(proxies["a.bst"]) == (1 if stamped else 0), "A's own, or deferred to A's exit"


_NOBODY = ["setpriv", "--reuid=65534", "--regid=65534", "--clear-groups"]
_JUDGE = """import json, sys
from tools.jobserver import audit
inv, ns = sys.argv[1:3]
table = audit._pid_namespace_members()
print(json.dumps([audit._holder_is_gone(pid, inv, ns, table) for pid in (2, 7)]))
"""


def _hidepid_host():
    tools = all(shutil.which(tool) for tool in ("unshare", "setpriv", "nsenter"))
    probe = ["unshare", "-m", "sh", "-c", "mount -t proc -o hidepid=2 proc /proc"]
    return os.geteuid() == 0 and tools and subprocess.run(probe, capture_output=True, check=False).returncode == 0


def _children(pid):
    for _ in range(250):
        kids = pathlib.Path(f"/proc/{pid}/task/{pid}/children").read_text().split()
        if kids:
            return int(kids[0])
        time.sleep(0.02)
    pytest.fail(f"{pid} started no child")


_MOVED = "mount -t tmpfs t /mnt && mkdir /mnt/x && mount -t proc -o hidepid=2 proc /mnt/x"
_MOUNTS = {
    "hidepid=2": ("mount -t proc -o hidepid=2 proc /proc", [False, False]),
    "empty-source": ("mount -t proc -o hidepid=2 '' /proc", [False, False]),
    "listed-before-the-mount-below": (
        f"{_MOVED} && mount -t proc proc /proc && mount --move /mnt/x /proc",
        [False] * 2,
    ),
    "hidepid=0": ("mount -t proc -o hidepid=0 proc /proc", [False, True]),
}


@pytest.mark.skipif(not _hidepid_host(), reason="needs root, unshare -m, setpriv, nsenter and a hidepid proc mount")
@pytest.mark.parametrize(("mount", "verdicts"), _MOUNTS.values(), ids=_MOUNTS)
def test_1581_a_root_holder_hidepid_hides_is_not_refunded(mount, verdicts):
    """UX-1581 on a real kernel: a sandbox of 65534, a root `sleep` entered into it (pid 2), an auditor of 65534.
    Under hidepid=2 its pid 1 alone is listed: nothing is refunded - whatever the source, whatever mountinfo's
    order; shown, the setns'd holder alone is unknown."""
    sandbox = subprocess.Popen([*_NOBODY, "unshare", "-U", "-r", "-p", "-f", "sleep", "60"])
    holder, init = None, _children(sandbox.pid)
    try:
        holder = subprocess.Popen(["nsenter", "-t", str(init), "-p", "--", "sleep", "60"])
        _children(holder.pid)
        ns = os.readlink(f"/proc/{init}/ns/pid")
        judge = [*_NOBODY, "python3", "-c", _JUDGE, str(sandbox.pid), ns]
        script = f'{mount} && exec "$@"'
        out = subprocess.run(["unshare", "-m", "sh", "-c", script, "sh", *judge], cwd=REPO, capture_output=True)
        assert json.loads(out.stdout or b"null") == verdicts, out.stderr.decode()
    finally:
        os.kill(init, signal.SIGKILL)  # the namespace's pid 1: every process in it goes with it
        for proc in filter(None, (holder, sandbox)):
            proc.kill()
            proc.wait()


def _counted_scan(tmp_path, monkeypatch, euid, reuse=None):
    """Two scans of a /proc of `euid`'s (the files' owner, or another): host pids 300..399, and pid 1 and 5 of
    `pid:[999]` at 201 and 205. Each scan's table and reads, `{(pid, file): count}`; `reuse`, an inode, makes host
    pid 300 pid 7 of `pid:[999]` after the first."""
    proc = _fake_proc(tmp_path, {201: ("pid:[999]", 1), 205: ("pid:[999]", 5)})
    me = os.getuid() + (euid == "other")
    real = os.getuid() + 2  # real, effective, saved: none the fsuid, which alone decides
    (proc / "self" / "status").write_text(f"State:\tR\nNSpid:\t100\nUid:\t{real}\t{real}\t{real}\t{me}\n")
    for pid in range(300, 400):
        (proc / str(pid) / "ns").mkdir(parents=True)
        (proc / str(pid) / "ns" / "pid").symlink_to(os.readlink("/proc/self/ns/pid"))
        (proc / str(pid) / "status").write_text(f"State:\tS\nNSpid:\t{pid}\n")
    for pid in (*range(300, 400), 201, 205):
        (proc / str(pid) / "stat").write_text(f"{pid} (sh) S {'1 ' * 18}{pid}\n")
    reads, real_open, real_stat, stats = collections.Counter(), open, os.stat, {}

    def opened(path, *args, **kwargs):
        reads[tuple(str(path).split("/")[-2:])] += "/self/" not in str(path)
        return real_open(path, *args, **kwargs)

    def readlink(path, *args, **kwargs):
        reads[(str(path).split("/")[-3], "ns")] += "/self/" not in str(path)
        return os.readlink(path, *args, **kwargs)

    jobserver_harness.patch_actors(monkeypatch, "open", opened)
    seam = jobserver_harness._Module(os, readlink=readlink, stat=lambda path: stats.get(str(path)) or real_stat(path))
    jobserver_harness.patch_actors(monkeypatch, "os", seam)
    seen = []
    for _scan in range(2):
        reads.clear()
        table = audit_mod._pid_namespace_members(str(proc))
        seen.append((table, {key: count for key, count in reads.items() if count}))
        if reuse:
            (proc / "300" / "ns" / "pid").unlink()
            (proc / "300" / "ns" / "pid").symlink_to("pid:[999]")
            (proc / "300" / "status").write_text("State:\tS\nNSpid:\t300\t7\n")
            old = real_stat(proc / "300")
            stats[str(proc / "300")] = types.SimpleNamespace(
                st_uid=old.st_uid, st_dev=old.st_dev, st_ino=reuse, st_ctime_ns=old.st_ctime_ns
            )
    return seen


@pytest.mark.parametrize(("euid", "host"), [("other", ("status",)), ("own", ("stat", "ns"))], ids=["other", "own"])
def test_1582_a_host_entry_costs_one_read_then_none(tmp_path, monkeypatch, euid, host):
    """UX-1582: a host entry of another euid costs one status read on the first scan - no start, no `ns` link -
    and any host entry nothing past its stat after. The namespace's entries are still read in full, every scan."""
    (first, reads), (second, again) = _counted_scan(tmp_path, monkeypatch, euid)
    nested = {(pid, file): 1 for pid in ("201", "205") for file in ("stat", "ns", "status")}
    nested |= {(pid, "status"): 2 for pid in ("201", "205") if euid == "other"}  # its depth, then its full read
    assert reads == {**nested, **{(str(pid), file): 1 for pid in range(300, 400) for file in host}}
    assert again == nested
    assert first == second == ({"pid:[999]": {1, 5}}, set())


@pytest.mark.parametrize("euid", ["other", "own"])
def test_1582_a_pid_reused_by_a_nested_process_is_read_again(tmp_path, monkeypatch, euid):
    """Host pid 300, skipped by its stat identity, is reused (a new inode) by pid 7 of the namespace: read in full."""
    _first, ((members, _unknown), reads) = _counted_scan(tmp_path, monkeypatch, euid, reuse=1 << 40)
    assert members == {"pid:[999]": {1, 5, 7}}
    assert reads[("300", "ns")] == 1


@pytest.mark.parametrize("euid", ["other", "own"])
def test_1720_a_comm_that_is_not_utf_8_breaks_no_scan(tmp_path, euid):
    """UX-1720: `PR_SET_NAME` takes any byte. A host process and a namespace member each named `x\\xff` are read:
    the host one for its depth (another euid's) or not at all, the member in full."""
    proc = _fake_proc(tmp_path, {201: ("pid:[999]", 1), 205: ("pid:[999]", 5)})
    me = os.getuid() + (euid == "other")
    (proc / "self" / "status").write_text(f"State:\tR\nNSpid:\t100\nUid:\t{me}\t{me}\t{me}\t{me}\n")
    (proc / "300" / "ns").mkdir(parents=True)
    (proc / "300" / "ns" / "pid").symlink_to(os.readlink("/proc/self/ns/pid"))
    (proc / "300" / "status").write_bytes(b"Name:\tx\xff\nState:\tS\nNSpid:\t300\n")
    (proc / "205" / "status").write_bytes(b"Name:\tx\xff\nState:\tS\nNSpid:\t205\t5\n")
    assert audit_mod._pid_namespace_members(str(proc)) == ({"pid:[999]": {1, 5}}, set())
