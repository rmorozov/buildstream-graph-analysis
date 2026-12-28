"""UX-1512: `bga-token` under ptrace - every syscall entry from its first touch of the vault to exit is a
site, and one site may take a fault: a signal to the helper or its group, SIGKILL, the tool killed, a ledger
append refused (ENOSPC), cut short or past RLIMIT_FSIZE, a write-back refused once (EAGAIN), or the poll's
deadline passed. `CATCHABLE` is signal(7)'s Term and Core set less KILL and the synchronous faults.
UX-1543: a site may be `(label, nth)`, the nth syscall so labelled (a relay's ticks move indices between runs);
`relay_walk(seed, sites, tokens)` picks a fault and a labelled step of the relay's for it.

x86_64 only (the registers are read by name). The helper is traced with PTRACE_SYSCALL from exec; its
forked child is not traced. `build_helper` is the one build of this tree's `token.c` the suite runs.
"""

import ctypes
import errno
import hashlib
import json
import os
import pathlib
import random
import resource
import signal
import subprocess
import tempfile
import threading
import time

REPO = pathlib.Path(__file__).resolve().parents[1]
TOKEN_C = REPO / "tools/jobserver/client/token.c"

PTRACE_TRACEME, PTRACE_SYSCALL, PTRACE_GETREGS, PTRACE_SETREGS, PTRACE_SETOPTIONS = 0, 24, 12, 13, 0x4200
PTRACE_O_TRACESYSGOOD, PTRACE_O_EXITKILL = 1, 0x100000
WALL = 0x40000000
SYSCALLS = {0: "read", 1: "write", 3: "close", 7: "poll", 14: "sigprocmask", 39: "getpid", 56: "clone", 61: "wait4"}
SYSCALLS.update({62: "kill", 127: "sigpending", 128: "sigtimedwait", 231: "exit_group", 257: "openat"})
SYSCALLS.update({16: "ioctl", 22: "pipe", 293: "pipe2", 72: "fcntl", 292: "dup3"})
F_DUPFD_CLOEXEC = 1030
STANDARD = "HUP INT QUIT ABRT USR1 USR2 PIPE ALRM TERM STKFLT XCPU XFSZ VTALRM PROF IO PWR"
RT = [f"SIGRTMIN+{k}" for k in range(signal.SIGRTMAX - signal.SIGRTMIN + 1)]
CATCHABLE = (*(f"SIG{name}" for name in STANDARD.split()), *RT)


def signum(name):
    """`SIGTERM` or `SIGRTMIN+3` as a number."""
    base, _, k = name.partition("+")
    return getattr(signal, base) + int(k or 0)


MASK = (1 << 64) - 1


REGS = "r15 r14 r13 r12 rbp rbx r11 r10 r9 r8 rax rcx rdx rsi rdi orig_rax rip cs eflags rsp ss fs_base gs_base"


class Regs(ctypes.Structure):
    _fields_ = [(name, ctypes.c_ulong) for name in [*REGS.split(" "), "ds", "es", "fs", "gs"]]


_libc = ctypes.CDLL(None, use_errno=True)
_libc.ptrace.argtypes = [ctypes.c_long, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]
_libc.ptrace.restype = ctypes.c_long


def _ptrace(request, pid, addr=None, data=None):
    if _libc.ptrace(request, pid, addr, data) == -1:
        err = ctypes.get_errno()
        if err != errno.ESRCH:
            raise OSError(err, os.strerror(err))


def build_helper():
    """This tree's `token.c`, built once per source hash into the temp dir; None when it cannot be built."""
    from tools.native_trace import prebuilt

    digest = hashlib.sha256(TOKEN_C.read_bytes() + TOKEN_C.with_name("trust.h").read_bytes()).hexdigest()[:16]
    out = pathlib.Path(tempfile.gettempdir()) / f"bga-token-{digest}" / "bga-token"
    if out.is_file():
        return str(out)
    cc, _ = prebuilt.compiler()
    if cc is None:
        return None
    out.parent.mkdir(exist_ok=True)
    tmp = out.with_name(f"bga-token.{os.getpid()}")
    if subprocess.run(prebuilt.token_argv(cc, str(tmp)), capture_output=True).returncode != 0:
        return None
    os.replace(tmp, out)
    return str(out)


class Run:
    def __init__(self):
        self.sites, self.returncode, self.child, self.applied, self.pid = [], None, None, False, None


def _label(pid, regs, names):
    nr = regs.orig_rax
    call = SYSCALLS.get(nr, str(nr))
    if (call == "fcntl" and regs.rsi == F_DUPFD_CLOEXEC) or call == "dup3":
        return "dup subpool"  # UX-1797: the relay's `fifo:/proc/self/fd/N`; UX-1942: dup3 onto N itself
    fd = None
    if call in ("read", "write"):
        fd = regs.rdi
    elif call == "poll":
        with open(f"/proc/{pid}/mem", "rb") as mem:
            mem.seek(regs.rdi)
            fd = int.from_bytes(mem.read(4), "little", signed=True)
    if fd is None:
        return call
    try:
        link = os.readlink(f"/proc/{pid}/fd/{fd}")
        counts = {f"{path}.acquires" for path, name in names.items() if name == "ledger"}  # UX-1643: the row count
        target = names.get(link) or ("count" if link in counts else "other")
    except OSError:
        return call
    if call == "write" and target == "ledger":
        with open(f"/proc/{pid}/mem", "rb") as mem:
            mem.seek(regs.rsi)
            row = mem.read(regs.rdx)
        try:
            return f"write ledger {json.loads(row)['event']}"
        except ValueError:
            return "write ledger ?"
    return f"{call} {target}"


def _child(fsize):
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))  # a QUIT, ABRT or XCPU re-raised writes no core
    if fsize is not None:
        resource.setrlimit(resource.RLIMIT_FSIZE, (fsize, fsize))
    _libc.ptrace(PTRACE_TRACEME, 0, None, None)


def trace(argv, env, names, fault=None, budget_s=0.0, pass_fds=(), fsize=None, ready=None, cwd=None, begin=" vault"):
    """Run `argv` traced; `names` maps a readlink target to `vault`/`ledger`; `fault` is (site, kind[, whom]).

    `fsize` is the helper's RLIMIT_FSIZE from exec; `ready(run)` returns before the fault is done; sites start
    at the first label ending `begin` (UX-1516: `""` is every syscall from exec)."""
    run = Run()
    proc = subprocess.Popen(
        argv, env=env, start_new_session=True, pass_fds=pass_fds, cwd=cwd, preexec_fn=lambda: _child(fsize)
    )
    pid = run.pid = proc.pid
    watchdog = threading.Timer(30, lambda: os.kill(pid, signal.SIGKILL))
    watchdog.start()
    try:
        _, status = os.waitpid(pid, WALL)  # the exec's SIGTRAP
        _ptrace(PTRACE_SETOPTIONS, pid, None, PTRACE_O_TRACESYSGOOD | PTRACE_O_EXITKILL)
        entry, started, index, pending_exit, inject = True, False, -1, None, 0
        regs = Regs()
        while True:
            _ptrace(PTRACE_SYSCALL, pid, None, inject)
            inject = 0
            _, status = os.waitpid(pid, WALL)
            if os.WIFEXITED(status) or os.WIFSIGNALED(status):
                run.returncode = os.WEXITSTATUS(status) if os.WIFEXITED(status) else -os.WTERMSIG(status)
                break
            sig = os.WSTOPSIG(status)
            if sig != (signal.SIGTRAP | 0x80):
                inject = sig  # a signal-delivery stop: deliver it
                continue
            _ptrace(PTRACE_GETREGS, pid, None, ctypes.byref(regs))
            if not entry:
                entry = True
                if SYSCALLS.get(regs.orig_rax) == "clone" and run.child is None and 0 < regs.rax < 1 << 31:
                    run.child = regs.rax
                if pending_exit is not None:
                    regs.rax = pending_exit & MASK
                    _ptrace(PTRACE_SETREGS, pid, None, ctypes.byref(regs))
                    pending_exit = None
                continue
            entry = False
            label = _label(pid, regs, names)
            started = started or label.endswith(begin)
            if not started:
                continue
            index += 1
            run.sites.append(label)
            at = fault[0] if fault is not None else None
            if at == index or (isinstance(at, tuple) and at == (label, run.sites.count(label) - 1)):
                if ready is not None:
                    ready(run)
                pending_exit = _apply(pid, regs, run, fault, budget_s, names)
                run.applied = True
    finally:
        watchdog.cancel()
        proc.returncode = run.returncode if run.returncode is not None else proc.returncode
    return run


def _apply(pid, regs, run, fault, budget_s, names):
    """Do the fault at a syscall entry; the return value is the result to force at its exit, or None."""
    kind = fault[1]
    if kind in CATCHABLE or kind == "SIGKILL":
        (os.killpg if fault[2:] == ("group",) else os.kill)(pid, signum(kind))
        return None
    if kind == "fsize":  # the ledger as it stands is the limit, so this append starts past it
        ledger = next(path for path, name in names.items() if name == "ledger")
        size = os.path.getsize(ledger) if os.path.exists(ledger) else 0
        resource.prlimit(pid, resource.RLIMIT_FSIZE, (size, size))
        return None
    if kind == "pause":  # nothing: `ready(run)` ran while the helper sat at this syscall's entry
        return None
    if kind == "toolkill":
        os.kill(run.child, signal.SIGKILL)
        return None
    if kind == "short":
        regs.rdx = max(1, regs.rdx // 2)
        _ptrace(PTRACE_SETREGS, pid, None, ctypes.byref(regs))
        return None
    if kind == "deadline":
        time.sleep(budget_s)
    regs.orig_rax = MASK  # -1: the kernel skips the call, and its exit takes the forced result
    _ptrace(PTRACE_SETREGS, pid, None, ctypes.byref(regs))
    return {"ENOSPC": -errno.ENOSPC, "EAGAIN": -errno.EAGAIN, "EMFILE": -errno.EMFILE, "deadline": 0}[kind]


#: UX-1543: the relay's steps a fault can land on, by label: each holds a token between two of its moves.
RELAY_STEPS = {
    "signal": (
        "dup subpool",
        "read vault",
        "write ledger acquire",
        "write other",
        "read other",
        "write ledger release",
        "write vault",
    ),
    "SIGKILL": (
        "dup subpool",
        "write ledger acquire",
        "write other",
        "read other",
        "write ledger release",
        "write vault",
    ),
    "ENOSPC": ("write ledger acquire", "write ledger release"),
    "short": ("write ledger acquire", "write ledger release"),
    "EAGAIN": ("write vault",),
    "EMFILE": ("dup subpool",),
}


def relay_walk(seed, sites, tokens):
    """A seed picks a fault, a relay step it can land on and an occurrence of that step in `sites` (a clean run).

    Only the first `tokens`, the pool's own count: an offer retaken mid-walk adds one, by timing (UX-2195)."""
    rng = random.Random(seed)
    kind = rng.choice(sorted(k for k, steps in RELAY_STEPS.items() if any(step in sites for step in steps)))
    label = rng.choice([step for step in RELAY_STEPS[kind] if step in sites])
    nth = rng.randrange(min(sites.count(label), tokens))
    if kind == "signal":
        return ((label, nth), rng.choice(CATCHABLE), "self")
    return ((label, nth), kind, "self") if kind == "SIGKILL" else ((label, nth), kind)
