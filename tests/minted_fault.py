"""UX-1857: a make that mints, traced from exec, and its attached relay, each under at most one fault.

`drive(spec)` runs `python3 minted_fault.py drive SPEC` (a child subreaper), which traces make with
PTRACE_SYSCALL across its execs and returns once every descendant has exited: make's rc, its labelled sites,
the timed gate calls with the time the tracer held make, the fault's time, whether make outlived QUIET_S, and
what never quiesced. `relay_main` is `$BGA_TOKEN`:
the first relay to claim the fault runs under ptrace until it lands, every other one is the real helper.
A make site is ("send ctl +"|"send ctl ."|"read answer"|"read done"|"read pipe", nth), "read answer" the spawn's
`r`; "dupfd" and "close N" are kept for fds at 900 and up. A relay site is ("read vault"|"write pool"|
"read ctl"|"read ctl ."|"stop read pool"|"stop write vault"|"write ledger acquire"|"write ledger release", nth),
"read ctl ." the read of the stop byte (peeked through pidfd_getfd) and "stop " what follows it; a site ending in a
space matches every label it prefixes. A stall is the tracee held at the site's entry, as SIGSTOP would; a
`relaystop` is make's every attach relay SIGSTOPped there for STALL_S.
`direct` runs make untraced, with /proc unmounted in its mount
namespace when `noproc`; its seconds are `elapsed`. x86_64 only (token_fault's registers).
"""

import contextlib
import ctypes
import json
import os
import resource
import signal
import socket
import subprocess
import sys
import threading
import time

import token_fault
from token_fault import Regs, _libc, _ptrace

PTRACE_DETACH, PTRACE_O_TRACEEXEC, PTRACE_EVENT_EXEC = 17, 0x10, 4
PR_SET_CHILD_SUBREAPER = 36
NR = {0: "read", 1: "write", 3: "close", 44: "sendto", 53: "socketpair", 59: "execve", 72: "fcntl"}
F_DUPFD_CLOEXEC = 1030
FD_FLOOR = 900  # jsgate.c: its ctl, done and vault fds
STALL_S = 1.5
QUIET_S = 30.0


def _mem(pid, addr, n):
    with open(f"/proc/{pid}/mem", "rb") as mem:
        mem.seek(addr)
        return mem.read(n)


def _link(pid, fd):
    try:
        return os.readlink(f"/proc/{pid}/fd/{fd}")
    except OSError:
        return ""


class MakeLabels:
    """make's sites: the gate's ctl bytes, its done reads, its high fds, and reads of a pipe or GMfifo outside a
    spawn."""

    def __init__(self):
        self.spawning = False

    def __call__(self, pid, regs):
        call, fd = NR.get(regs.orig_rax), regs.rdi
        if call == "socketpair":
            self.spawning = True
            return "socketpair"
        if call == "sendto" and fd >= FD_FLOOR:
            self.spawning = False
            return "send ctl " + _mem(pid, regs.rsi, 1).decode("latin-1")
        if call == "read" and fd >= FD_FLOOR:
            return "read answer" if self.spawning else "read done"
        if call == "close" and fd >= FD_FLOOR:
            return f"close {fd}"
        if call == "fcntl" and regs.rsi == F_DUPFD_CLOEXEC:
            return "dupfd"
        if call == "read" and not self.spawning:
            link = _link(pid, fd)
            if link.startswith("pipe:") or "GMfifo" in link:
                return "read pipe"
        return call or str(regs.orig_rax)


class RelayLabels:
    """The relay's sites, its fds named from the argv and MAKEFLAGS it was exec'd with (read before its fork)."""

    def __init__(self, argv, ledger):
        spec = argv[argv.index("--attach") + 1]
        pool = spec[5:] if spec.startswith("fifo:") else os.readlink(f"/proc/self/fd/{spec.split(',')[0]}")
        auth = os.environ.get("MAKEFLAGS", "").rsplit("--jobserver-auth=", 1)[-1].split()[0]
        vault = auth[5:] if auth.startswith("fifo:") else os.readlink(f"/proc/self/fd/{auth.split(',')[0]}")
        ctl, done = (os.readlink(f"/proc/self/fd/{argv[argv.index(flag) + 1]}") for flag in ("--ctl", "--done"))
        self.names = {pool: "pool", vault: "vault", ledger: "ledger", ctl: "ctl", done: "done"}
        self.stopped = False

    def __call__(self, pid, regs):
        call = NR.get(regs.orig_rax)
        if call not in ("read", "write"):
            return call or str(regs.orig_rax)
        target = self.names.get(_link(pid, regs.rdi), "other")
        if call == "read" and target == "ctl" and not self.stopped and _peek(pid, regs.rdi).strip(b"+"):
            self.stopped = True
            return "read ctl ."
        if self.stopped and (call, target) in (("read", "pool"), ("write", "vault")):
            return f"stop {call} {target}"
        if call == "write" and target == "ledger":
            try:
                return f"write ledger {json.loads(_mem(pid, regs.rsi, regs.rdx))['event']}"
            except ValueError:
                return "write ledger ?"
        return f"{call} {target}"


def _peek(pid, fd):
    """What waits unread on the tracee's socket `fd`, through a dup of it."""
    try:
        pidfd = os.pidfd_open(pid)
    except OSError:
        return b""
    dup = _libc.syscall(438, pidfd, fd, 0)  # pidfd_getfd
    os.close(pidfd)
    if dup < 0:
        return b""
    with socket.socket(fileno=dup) as sock:
        try:
            return sock.recv(4096, socket.MSG_PEEK | socket.MSG_DONTWAIT)
        except OSError:
            return b""


def _signal(pids, sig):
    for pid in pids:
        with contextlib.suppress(OSError):
            os.kill(pid, sig)


def _matches(site, label, seen):
    """`seen` counts each site's matches so far; True at the nth."""
    name, nth = site
    if not (label == name or (name.endswith(" ") and label.startswith(name))):
        return False
    seen[name] = seen.get(name, 0) + 1
    return seen[name] - 1 == nth


def queued():
    """UX-2002: {tid: seconds it has waited on a run queue} (schedstat's second field) for every thread of this
    driver's tree, the relay included: the subreaper adopts it from its double fork."""
    waits, todo = {}, [os.getpid()]
    while todo:
        pid = todo.pop()
        try:
            tids = os.listdir(f"/proc/{pid}/task")
        except OSError:
            continue
        for tid in tids:
            try:
                with open(f"/proc/{pid}/task/{tid}/schedstat") as stat:
                    waits[tid] = int(stat.read().split()[1]) / 1e9
                with open(f"/proc/{pid}/task/{tid}/children") as kids:
                    todo += [int(kid) for kid in kids.read().split()]
            except (OSError, ValueError, IndexError):
                continue
    return waits


def own_queued(pid):
    """`pid`'s own run-queue seconds, or None once it is reaped."""
    try:
        with open(f"/proc/{pid}/schedstat") as stat:
            return int(stat.read().split()[1]) / 1e9
    except (OSError, ValueError, IndexError):
        return None


def share(before, after):
    """The run-queue seconds `after` adds over `before`, thread by thread (a thread new since counts from 0)."""
    return sum(wait - before.get(tid, 0.0) for tid, wait in after.items())


def trace(pid, labels, site=None, kind=None, keep=(), out=None):
    """Trace `pid` (stopped at its exec's SIGTRAP) to its exit: its status, with `out` filled in place.

    `out["sites"]` the labels; `out["events"]` [label, entry, exit, result, held at entry, held at exit, `queued()`
    at entry, at exit] for `keep`, held the seconds the tracer kept the tracee stopped so far (a stall included);
    `out["fault"]` its monotonic time. Kinds: SIGKILL, SIGINT, stall, relaystop, fsize (EFBIG from this append on,
    then detached). A `keep` entry ending in a space keeps every label it prefixes."""
    out = {} if out is None else out
    out.update(sites=[], events=[], fault=None, queued=None)
    _ptrace(token_fault.PTRACE_SETOPTIONS, pid, None, token_fault.PTRACE_O_TRACESYSGOOD | PTRACE_O_TRACEEXEC)
    regs, seen, inject, entry, pending, held = Regs(), {}, 0, True, None, 0.0
    stopped = time.monotonic()
    while True:
        held += time.monotonic() - stopped
        _ptrace(token_fault.PTRACE_SYSCALL, pid, None, inject)
        inject = 0
        _, status = os.waitpid(pid, token_fault.WALL)
        stopped = now = time.monotonic()
        if os.WIFEXITED(status) or os.WIFSIGNALED(status):
            return status
        out["queued"] = own_queued(pid)  # its last stop's reading: reaped, it has none
        sig = os.WSTOPSIG(status)
        if status >> 8 == signal.SIGTRAP | PTRACE_EVENT_EXEC << 8:
            continue
        if sig != signal.SIGTRAP | 0x80:
            inject = sig
            continue
        _ptrace(token_fault.PTRACE_GETREGS, pid, None, ctypes.byref(regs))
        if not entry:
            entry = True
            if pending is not None:
                pending[2:] = [now, ctypes.c_long(regs.rax).value, pending[4], held, pending[6], queued()]
                pending = None
            continue
        entry = False
        if NR.get(regs.orig_rax) == "execve":
            continue  # its exit stop follows the exec event in the new image
        label = labels(pid, regs)
        out["sites"].append(label)
        if label in keep or any(k.endswith(" ") and label.startswith(k) for k in keep):
            pending = [label, now, None, None, held, None, queued(), None]
            out["events"].append(pending)
        if site is not None and out["fault"] is None and _matches(site, label, seen):
            out["fault"] = now
            if kind in ("SIGKILL", "SIGINT"):
                os.kill(pid, getattr(signal, kind))
            elif kind == "stall":
                time.sleep(STALL_S)
            elif kind == "relaystop":
                relays = [k for k in _descendants(os.getpid()) if "--attach" in _cmdline(k)]
                for relay in relays:
                    os.kill(relay, signal.SIGSTOP)
                threading.Timer(STALL_S, _signal, (relays, signal.SIGCONT)).start()
            elif kind == "fsize":
                ledger = next(path for path, name in labels.names.items() if name == "ledger")
                size = os.path.getsize(ledger)
                resource.prlimit(pid, resource.RLIMIT_FSIZE, (size, size))
                _ptrace(PTRACE_DETACH, pid, None, None)
                os.waitid(os.P_PID, pid, os.WEXITED | os.WNOWAIT)
                out["queued"] = own_queued(pid)  # the zombie's, before the reap takes it
                _, status = os.waitpid(pid, 0)
                return status


def _traced_child(argv, env, keep_fds=()):
    """Fork `argv` under PTRACE_TRACEME; the child keeps `keep_fds` and every fd it inherited."""
    pid = os.fork()
    if pid == 0:
        try:
            resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
            for fd in keep_fds:
                os.set_inheritable(fd, True)
            _libc.ptrace(token_fault.PTRACE_TRACEME, 0, None, None)
            os.execve(argv[0], argv, env)
        finally:
            os._exit(127)
    _, status = os.waitpid(pid, token_fault.WALL)  # the exec's SIGTRAP
    assert os.WIFSTOPPED(status), status
    return pid


def _code(status):
    return os.WEXITSTATUS(status) if os.WIFEXITED(status) else -os.WTERMSIG(status)


def _descendants(root):
    kids = {}
    for name in os.listdir("/proc"):
        try:
            stat = open(f"/proc/{name}/stat").read()
        except (OSError, ValueError):
            continue
        ppid = int(stat.rsplit(")", 1)[1].split()[1])
        if name.isdigit():
            kids.setdefault(ppid, []).append(int(name))
    found, todo = [], list(kids.get(root, []))
    while todo:
        pid = todo.pop()
        found.append(pid)
        todo.extend(kids.get(pid, []))
    return found


def _cmdline(pid):
    try:
        return open(f"/proc/{pid}/cmdline", "rb").read().replace(b"\0", b" ").decode(errors="replace").strip()
    except OSError:
        return "?"


def _quiesce(deadline):
    """Reap every orphan until none is left; what is still alive at `deadline` is named, then killed."""
    while time.monotonic() < deadline:
        try:
            if os.waitpid(-1, os.WNOHANG)[0] == 0:
                time.sleep(0.01)
        except ChildProcessError:
            return []
    hung = [_cmdline(pid) for pid in _descendants(os.getpid())]
    for pid in _descendants(os.getpid()):
        with contextlib.suppress(OSError):
            os.kill(pid, signal.SIGKILL)
    while True:
        try:
            os.waitpid(-1, 0)
        except ChildProcessError:
            return hung


def _no_proc():
    """In make's fork before its exec: its own mount namespace, /proc gone."""
    os.unshare(os.CLONE_NEWNS)
    _libc.mount(None, b"/", None, 0x4000 | 0x40000, None)  # MS_REC | MS_PRIVATE
    _libc.umount2(b"/proc", 2)  # MNT_DETACH


def drive_main(spec):
    """The driver's side: make under trace, then quiescence; the result as one JSON line on stdout."""
    _libc.prctl(PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0)
    env, keep = dict(spec["env"]), ()
    if spec.get("pair"):  # 4.3 reads the vault as an fd pair, as the shim hands an older make the FIFO
        fd = os.open(spec["vault"], os.O_RDWR)
        env["MAKEFLAGS"] = f" -j4 --jobserver-auth={fd},{fd}"
        keep = (fd,)
    else:
        env["MAKEFLAGS"] = f" -j4 --jobserver-auth=fifo:{spec['vault']}"
    os.chdir(spec["cwd"])
    with open(spec["stderr"], "wb") as err:
        os.dup2(err.fileno(), 2)
    direct = spec.get("direct")
    began = time.monotonic()
    if direct:
        proc = subprocess.Popen(spec["argv"], env=env, pass_fds=keep, preexec_fn=_no_proc if spec["noproc"] else None)
        pid = proc.pid
    else:
        pid = _traced_child(spec["argv"], env, keep)
    for fd in keep:
        os.close(fd)
    out = {"watchdog": False}

    def bite():
        out["watchdog"] = True
        os.kill(pid, signal.SIGKILL)

    watchdog = threading.Timer(spec.get("limit", QUIET_S), bite)
    watchdog.start()
    try:
        site = tuple(spec["site"]) if spec.get("site") else None
        keep = {"socketpair", "send ctl +", "send ctl .", "read done", "dupfd", "close "}
        if direct:
            status = proc.wait()
            out.update(sites=[], events=[], fault=None)
        else:
            status = trace(pid, MakeLabels(), site, spec.get("kind"), keep, out)
    finally:
        watchdog.cancel()
    out["elapsed"] = time.monotonic() - began
    out["rc"] = status if direct else _code(status)
    out["hung"] = _quiesce(time.monotonic() + QUIET_S)
    print(json.dumps(out))


def drive(spec, timeout=None):
    """Run the driver on `spec` (argv, env, cwd, vault, pair, stderr, site, kind): its result."""
    proc = subprocess.run(
        [sys.executable, __file__, "drive", json.dumps(spec)],
        capture_output=True, text=True, timeout=timeout or spec.get("limit", QUIET_S) + 60,
    )  # fmt: skip
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout.splitlines()[-1])


def relay_main(argv):
    """`$BGA_TOKEN`: the first relay of a cell with a relay fault (BGA_WALK_RELAY) runs traced; the rest exec."""
    helper, spec = os.environ["BGA_WALK_HELPER"], json.loads(os.environ.get("BGA_WALK_RELAY") or "null")
    claimed = False
    if spec and argv[1:2] == ["relay"]:
        try:
            os.close(os.open(spec["claim"], os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            claimed = True
        except FileExistsError:
            pass
    if not claimed:
        os.execv(helper, [helper, *argv[1:]])
    labels = RelayLabels(argv, spec["ledger"])
    pid = _traced_child([helper, *argv[1:]], dict(os.environ))
    os.closerange(3, resource.getrlimit(resource.RLIMIT_NOFILE)[0])  # ctl, done and both pools: the relay's alone
    out = {}
    status = trace(pid, labels, tuple(spec["site"]), spec["kind"], out=out)
    with open(spec["log"], "w") as log:
        json.dump(
            {
                "sites": out["sites"],
                "fault": out["fault"],
                "status": _code(status),
                "pid": pid,
                "queued": out["queued"],
            },
            log,
        )
    os._exit(_code(status) & 0xFF if os.WIFEXITED(status) else 128 + os.WTERMSIG(status))


def relay_script(path):
    """An executable `$BGA_TOKEN` at `path` that runs `relay_main` from this module."""
    with open(path, "w") as script:
        script.write(f"#!{sys.executable}\nimport sys\nsys.path.insert(0, {os.path.dirname(__file__)!r})\n")
        script.write("import minted_fault\nminted_fault.relay_main(sys.argv)\n")
    os.chmod(path, 0o755)
    return path


if __name__ == "__main__" and sys.argv[1] == "drive":
    drive_main(json.loads(sys.argv[2]))
