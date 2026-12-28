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
space matches every label it prefixes. A `stall [S]` is the tracee held at the site's entry, as SIGSTOP would; a
`relaystop [S]` is make's every attach relay SIGSTOPped there for S (STALL_S). UX-1910: a `relay N` traced as `relay_main`
(`HandLabels`) labels its hand-off's syscalls `hand ...`; `holder ...` and `both ...` kinds act on its holder too.
`kills` SIGKILLs a descendant whose argv holds a pattern (no `relay`) at a time; `reap` runs a command untraced.
`direct` runs make untraced, with /proc unmounted in its mount namespace when `noproc`; its seconds are `elapsed`.
x86_64 only (token_fault's registers).
"""

import contextlib
import ctypes
import json
import math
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
NR = {0: "read", 1: "write", 3: "close", 44: "sendto", 53: "socketpair", 56: "clone", 59: "execve", 72: "fcntl"}
WAITS = {7: "poll", 35: "nanosleep", 61: "wait4", 230: "clock_nanosleep", 231: "exit_group", 271: "ppoll"}
F_DUPFD_CLOEXEC = 1030
FD_FLOOR = 900  # jsgate.c: its ctl, done and vault fds
STALL_S = 1.5
SLOW_S = 0.015  # UX-2697: past the 10 ms polls: a call the tracee waited in, named by a red window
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


class HandLabels:
    """UX-1910: relay_main's sites, `write ledger EVENT` and `write g`, prefixed `hand ` after its second fork."""

    def __init__(self, ledger):
        self.names, self.forks = {ledger: "ledger"}, 0

    def __call__(self, pid, regs):
        call = NR.get(regs.orig_rax)
        self.forks += call == "clone"
        hand = "hand " if self.forks >= 2 and call != "clone" else ""
        link = _link(pid, regs.rdi) if call == "write" else ""
        if link in self.names:
            try:
                return f"{hand}write ledger {json.loads(_mem(pid, regs.rsi, regs.rdx))['event']}"
            except ValueError:
                return f"{hand}write ledger ?"
        if link.startswith("pipe:") and regs.rdx == 1 and _mem(pid, regs.rsi, 1) == b"g":
            return f"{hand}write g"
        return hand + (call or str(regs.orig_rax))


def holders(relay):
    """relay_main's detached holders: its own argv in another pid."""
    argv = open(f"/proc/{relay}/cmdline", "rb").read()
    return [pid for pid in _descendants(os.getpid()) if pid != relay and _cmdline(pid, raw=True) == argv]


def _gone(pids, deadline):
    """Until no pid in `pids` runs (a zombie has closed its fds), or `deadline`."""
    while time.monotonic() < deadline and any(_state(pid) not in ("Z", "") for pid in pids):
        time.sleep(0.001)


def _state(pid):
    try:
        return open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()[0]
    except OSError:
        return ""


def _doing(pid):
    """`pid`'s state letter, and the call and kernel function it is in: "S in ppoll (do_poll)", or "gone"."""
    said = _state(pid) or "gone"
    with contextlib.suppress(OSError, ValueError, IndexError):
        nr = int(open(f"/proc/{pid}/syscall").read().split()[0])  # "running" is no int: it is in no call
        said += f" in {(NR | WAITS).get(nr, nr)}"
        where = open(f"/proc/{pid}/wchan").read()
        said += f" ({where})" if where not in ("", "0") else ""
    return said


def _waiting(events):
    """The event that opened the gate wait make is in now, or None (`_windows` in the walk pairs them the same)."""
    for event in reversed(events[-50:]):
        if event[0] in ("socketpair", "send ctl ."):
            return event
        if event[0] == "send ctl +" or event[0].startswith("close "):
            return None
    return None


def _watch_relays(out):
    """UX-3295: `out["relays"]`, [who, what, from, to] of each attach relay while make is in a gate wait, read each
    5 ms and joined while it does not change; `the driver` is who when no read was made for over `SLOW_S`."""
    rows, wait, relays, last = out["relays"], None, {}, 0.0
    while "elapsed" not in out:
        time.sleep(0.005)
        opened = _waiting(out.get("events", []))
        if opened is None:
            continue
        if opened is not wait:
            wait, last, argvs = opened, opened[1], {pid: _cmdline(pid) for pid in _descendants(os.getpid())}
            # relay_main's own python has the relay's argv too
            relays = {
                p: None for p, argv in argvs.items() if "--attach" in argv and not argv.startswith(sys.executable)
            }
        now = time.monotonic()
        if now - last > SLOW_S:
            rows.append(["the driver", "did not run", last, now])
        last = now
        for pid, row in relays.items():
            what = _doing(pid)
            if row is None or row[1] != what:
                relays[pid] = row = [f"relay {pid}", what, now, now]
                rows.append(row)
            row[3] = now


def _acquired(ledger, pids, deadline):
    """SIGKILL `pids` once one of them has an `acquire` row, or at `deadline`."""
    while time.monotonic() < deadline:
        with contextlib.suppress(OSError):
            if any(f'"event":"acquire","tool":"make-relay","pid":{pid},' in open(ledger).read() for pid in pids):
                break
        time.sleep(0.005)
    _signal(pids, signal.SIGKILL)


def _hand_fault(pid, kind, ledger, out):
    """`holder SIGKILL|later|acquired|fsize` or `both SIGKILL`, at a relay_main site."""
    found = holders(pid)
    out["holders"] = found
    if kind in ("holder SIGKILL", "both SIGKILL"):
        _signal(found + [pid] * kind.startswith("both"), signal.SIGKILL)
        _gone(found, time.monotonic() + 1)  # its fds closed before relay_main's next syscall
    elif kind == "holder later":  # `g` lands while it is stopped, and it dies before its acquire
        _signal(found, signal.SIGSTOP)
        threading.Timer(0.3, _signal, (found, signal.SIGKILL)).start()
    elif kind == "holder acquired":
        threading.Thread(target=_acquired, args=(ledger, found, time.monotonic() + 5)).start()
    elif kind == "holder fsize":  # EFBIG on its acquire: one byte is less than any row
        for holder in found:
            resource.prlimit(holder, resource.RLIMIT_FSIZE, (1, 1))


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
    `out["slow"]` (UX-2697) [label, entry, exit] of each call over `SLOW_S`, `out["fault"]` its monotonic time. Kinds: SIGKILL, SIGINT, stall, relaystop, fsize (EFBIG from this append on,
    then detached). A `keep` entry ending in a space keeps every label it prefixes."""
    out = {} if out is None else out
    out.update(sites=[], events=[], slow=[], fault=None, queued=None)
    _ptrace(token_fault.PTRACE_SETOPTIONS, pid, None, token_fault.PTRACE_O_TRACESYSGOOD | PTRACE_O_TRACEEXEC)
    regs, seen, inject, entry, pending, held = Regs(), {}, 0, True, None, 0.0
    label, began = None, math.inf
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
            if now - began > SLOW_S:
                out["slow"].append([label, began, now])
            began = math.inf
            if pending is not None:
                pending[2:] = [now, ctypes.c_long(regs.rax).value, pending[4], held, pending[6], queued()]
                pending = None
            continue
        entry = False
        if NR.get(regs.orig_rax) == "execve":
            continue  # its exit stop follows the exec event in the new image
        label = labels(pid, regs)
        out["sites"].append(label)
        began = now
        if label in keep or any(k.endswith(" ") and label.startswith(k) for k in keep):
            pending = [label, now, None, None, held, None, queued(), None]
            out["events"].append(pending)
        if site is not None and out["fault"] is None and _matches(site, label, seen):
            out["fault"] = now
            if kind in ("SIGKILL", "SIGINT", "SIGTERM", "SIGHUP"):
                os.kill(pid, getattr(signal, kind))
            elif kind.startswith(("holder ", "both ")):
                _hand_fault(pid, kind, next(iter(labels.names)), out)
            elif kind.startswith("stall"):
                time.sleep(float(kind[len("stall ") :] or STALL_S))
            elif kind.startswith("relaystop"):
                relays = [k for k in _descendants(os.getpid()) if "--attach" in _cmdline(k)]
                for relay in relays:
                    os.kill(relay, signal.SIGSTOP)
                threading.Timer(float(kind[len("relaystop ") :] or STALL_S), _signal, (relays, signal.SIGCONT)).start()
            elif kind == "fsize":
                ledger = next(path for path, name in labels.names.items() if name == "ledger")
                size = os.path.getsize(ledger)
                resource.prlimit(pid, resource.RLIMIT_FSIZE, (size, size))
                _ptrace(PTRACE_DETACH, pid, None, None)
                os.waitid(os.P_PID, pid, os.WEXITED | os.WNOWAIT)
                out["queued"] = own_queued(pid)  # the zombie's, before the reap takes it
                _, status = os.waitpid(pid, 0)
                return status


def _traced_child(argv, env, keep_fds=(), nofile=None, closed=()):
    """Fork `argv` under PTRACE_TRACEME; the child keeps `keep_fds` and every fd it inherited but `closed`."""
    pid = os.fork()
    if pid == 0:
        try:
            resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
            signal.signal(signal.SIGPIPE, signal.SIG_DFL)  # python's SIG_IGN is no make's
            if nofile:
                resource.setrlimit(resource.RLIMIT_NOFILE, (nofile, nofile))  # make raises its soft limit to the hard
            for fd in keep_fds:
                os.set_inheritable(fd, True)
            for fd in closed:
                os.close(fd)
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


def _cmdline(pid, raw=False):
    try:
        argv = open(f"/proc/{pid}/cmdline", "rb").read()
    except OSError:
        return b"" if raw else "?"
    return argv if raw else argv.replace(b"\0", b" ").decode(errors="replace").strip()


def _named(pattern, argv):
    """`pattern` in `argv`, a relay's only when the pattern names one, never a `sh -c` line's."""
    return pattern in argv and ("relay" in pattern or "relay" not in argv) and not argv.startswith("sh -c ")


def _start(pid):
    try:
        return int(open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()[19])
    except (OSError, ValueError, IndexError):
        return 0


SETTLED_S = 0.15  # every target of a cell's kills is up by then with cores free: 0.145 s at most measured


def _target(pattern):
    """(N, name) of an `N:name` pattern, ("", name) of a plain one."""
    nth, _, name = pattern.partition(":") if pattern[:1].isdigit() else ("", "", pattern)
    return nth, name


def _late(kills, t0):
    """Seconds past SETTLED_S until every target of `kills` had started: under load a clock from t0 outruns them."""
    waiting = {pattern for pattern, *_ in kills}
    while waiting:
        up = [_cmdline(pid) for pid in _descendants(os.getpid())]
        for nth, name, pattern in [(*_target(pattern), pattern) for pattern in waiting]:
            if sum(_named(name, argv) for argv in up) > int(nth or 0):
                waiting.discard(pattern)
        time.sleep(0.01 if waiting else 0)
    return max(0.0, time.monotonic() - t0 - SETTLED_S)


def _kill_at(kills, t0, out):
    """Each (pattern, seconds[, signal]): SIGKILL (or the signal) every descendant `_named` by it, at t0 + `_late` +
    seconds. `N:pattern` is the Nth match by start (then pid: a tick is 10 ms), the same pid at each later use of it."""
    out["late"] = _late(kills, t0)
    t0 += out["late"]
    chosen = {}
    for pattern, at, *sig in sorted(kills, key=lambda kill: kill[1]):
        time.sleep(max(0.0, t0 + at - time.monotonic()))
        nth, name = _target(pattern)
        found = chosen.get(pattern) or [p for p in _descendants(os.getpid()) if _named(name, _cmdline(p))]
        if nth and pattern not in chosen:
            found = chosen[pattern] = sorted(found, key=lambda p: (_start(p), p))[int(nth) : int(nth) + 1]
        # Said before the send: the target can end, and the run be read, before the call returns.
        out.setdefault("killed", []).append([pattern, time.monotonic() - t0, len(found)])
        _signal(found, getattr(signal, sig[0] if sig else "SIGKILL"))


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


CLONE_NEWNS, CLONE_NEWUSER = 0x00020000, 0x10000000


def _unshare(flags):
    """unshare(2) through libc: `os.unshare` is Python 3.12+, and the floor is 3.11 (UX-2181)."""
    if _libc.unshare(flags):
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err))


def _own_mount_ns():
    """A private mount namespace of its own; unprivileged, inside a user namespace mapping this uid to 0."""
    if os.geteuid():
        uid, gid = os.getuid(), os.getgid()
        _unshare(CLONE_NEWUSER | CLONE_NEWNS)
        for name, text in (("setgroups", "deny"), ("uid_map", f"0 {uid} 1"), ("gid_map", f"0 {gid} 1")):
            with open(f"/proc/self/{name}", "w") as out:
                out.write(text)
    else:
        _unshare(CLONE_NEWNS)
    _libc.mount(None, b"/", None, 0x4000 | 0x40000, None)  # MS_REC | MS_PRIVATE


def _no_proc():
    """In make's fork before its exec: its own mount namespace, /proc gone (unmounted, or under an empty tmpfs)."""
    _own_mount_ns()
    # a user namespace's copy of /proc is locked to its parent: it cannot be unmounted, only covered
    if _libc.umount2(b"/proc", 2) and _libc.mount(b"tmpfs", b"/proc", b"tmpfs", 0x1, None):  # MNT_DETACH, MS_RDONLY
        os._exit(125)


def _noexec(path, src):
    """UX-1859: in make's fork before its exec: `path` a noexec tmpfs of its own mount namespace, holding `src`."""
    _own_mount_ns()
    if _libc.mount(b"tmpfs", path.encode(), b"tmpfs", 0x8, None):  # MS_NOEXEC
        os._exit(125)
    with open(src, "rb") as one, open(os.path.join(path, os.path.basename(src)), "wb") as two:
        two.write(one.read())


def _before_exec(spec):
    """The direct child's setup: /proc unmounted, a noexec preload dir, or a lower RLIMIT_NOFILE."""

    def setup():
        if spec.get("noproc"):
            _no_proc()
        if spec.get("noexec"):
            _noexec(*spec["noexec"])
        if spec.get("nofile"):
            resource.setrlimit(resource.RLIMIT_NOFILE, (spec["nofile"], spec["nofile"]))

    return setup if spec.get("noproc") or spec.get("noexec") or spec.get("nofile") else None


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
    if spec.get("flags") is not None:  # UX-1859: a MAKEFLAGS of the cell's own, `{auth}` the vault's auth word
        env["MAKEFLAGS"] = spec["flags"].format(auth=env["MAKEFLAGS"].split()[-1])
    os.chdir(spec["cwd"])
    with open(spec["stderr"], "wb") as err:
        os.dup2(err.fileno(), 2)
    direct = spec.get("direct")
    began = time.monotonic()
    if direct:
        proc = subprocess.Popen(spec["argv"], env=env, pass_fds=keep, preexec_fn=_before_exec(spec))
        pid = proc.pid
    else:
        pid = _traced_child(spec["argv"], env, keep, spec.get("nofile"), spec.get("shut", ()))
    t0 = time.monotonic()
    for fd in keep:
        os.close(fd)
    out = {"watchdog": False, "relays": []}
    threading.Thread(target=_kill_at, args=(spec.get("kills", []), t0, out), daemon=True).start()

    threading.Thread(target=_watch_relays, args=(out,), daemon=True).start()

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
            labels = HandLabels(spec["ledger"]) if spec.get("hand") else MakeLabels()
            status = trace(pid, labels, site, spec.get("kind"), keep, out)
    finally:
        watchdog.cancel()
    out["elapsed"], out["ended"] = time.monotonic() - began, time.monotonic() - t0 - out.get("late", 0.0)
    out["rc"] = status if direct else _code(status)
    if spec.get("hand") and "holders" not in out:  # relay_main gone: its holder is its argv in another pid
        argv = "\0".join(spec["argv"]).encode() + b"\0"
        out["holders"] = [p for p in _descendants(os.getpid()) if _cmdline(p, raw=True) == argv]
    out["hung"] = _quiesce(time.monotonic() + QUIET_S)
    print(json.dumps({**out, "relays": list(out["relays"])}))


def reap_main(spec):
    """`argv` untraced as a subreaper's child: its rc and end, then the fds of every live descendant whose argv holds
    `peek` at `linger` s, then every descendant SIGKILLed and reaped; one JSON line."""
    _libc.prctl(PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0)
    t0, out = time.monotonic(), {}
    proc = subprocess.Popen(spec["argv"], env=spec["env"], cwd=spec["cwd"], pass_fds=spec.get("fds", ()))
    for fd in spec.get("fds", ()):
        os.close(fd)
    threading.Thread(target=_kill_at, args=(spec.get("kills", []), t0, out), daemon=True).start()
    try:
        out["rc"] = proc.wait(timeout=QUIET_S)
    except subprocess.TimeoutExpired:  # still running: named by `ended`, then killed with the rest
        out["rc"] = None
    out["ended"] = time.monotonic() - t0 - out.get("late", 0.0)
    time.sleep(max(0.0, t0 + spec.get("linger", 0) - time.monotonic()))
    peek = [p for p in _descendants(os.getpid()) if spec.get("peek") and spec["peek"] in _cmdline(p)]
    out["peeked"] = {str(p): sorted(map(int, os.listdir(f"/proc/{p}/fd"))) for p in peek}
    out["hung"] = _quiesce(time.monotonic() + spec.get("quiet", 0))
    print(json.dumps(out))


def drive(spec, timeout=None, mode="drive"):
    """Run the driver on `spec` (argv, env, cwd, vault, pair, stderr, site, kind): its result."""
    proc = subprocess.run(
        [sys.executable, __file__, mode, "-"],
        input=json.dumps(spec),  # UX-1859: an argv near ARG_MAX never fits the driver's own
        capture_output=True,
        text=True,
        timeout=timeout or spec.get("limit", QUIET_S) + 60,
        pass_fds=spec.get("fds", ()),
    )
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


if __name__ == "__main__" and sys.argv[1] in ("drive", "reap"):
    (drive_main if sys.argv[1] == "drive" else reap_main)(
        json.loads(sys.stdin.read() if sys.argv[2] == "-" else sys.argv[2])
    )
