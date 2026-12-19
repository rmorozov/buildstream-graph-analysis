"""One cgroup v2 per lab run: discovery, the refusal probe, the joining shim, kill and wait, the stale sweep (UX-2275).

    python3 -m tools.vcpu.runcg --sweep [CGROUP]

A lab makes bga-lab-<pidns>-<pid>-<start>-<nonce>/ under its own cgroup (0::), with meter/ and run-<k>/
children; its identity is read through /proc/self and refused when /proc is another pid namespace's. A child
is born inside: the shim, a Python `-c` program, writes its pid to cgroup.procs, writes `joined` to the ack fd,
closes it and execs; no ack is `shim_join`. Teardown writes cgroup.kill, waits on cgroup.events (POLLPRI) for
`populated 0` and rmdirs, again on EBUSY, until its bound; what is left is `unreaped`. The sweep removes a dead
owner's dirs (same pid namespace, same uid or root) under a flock on the parent's fd, 1 s per dir (`stuck`
past it), and names what it cannot remove. The control dirs /tmp/bga-lab-* follow the same rule.
"""

import argparse
import contextlib
import errno
import fcntl
import os
import re
import secrets
import select
import shutil
import signal
import subprocess
import sys
import time

FILES = ("cgroup.kill", "cgroup.events", "cgroup.procs")
NAME = re.compile(r"^bga-lab-(\d+)-(\d+)-(\d+)-(\w+)$")
CONTROL_ROOT = "/tmp"
GONE = (errno.ENOENT, errno.ENODEV, errno.ESRCH)
SHIM = (
    "import os, sys\n"
    "cg, fd = sys.argv[1], int(sys.argv[2])\n"
    "with open(os.path.join(cg, 'cgroup.procs'), 'w') as f:\n"
    "    f.write(os.readlink('/proc/self'))\n"
    "os.write(fd, b'joined')\n"
    "os.close(fd)\n"
    "try:\n"
    "    os.execvp(sys.argv[3], sys.argv[3:])\n"
    "except OSError as e:\n"
    "    sys.stderr.write('shim: exec %s: %s\\n' % (sys.argv[3], e.strerror))\n"
    "    os._exit(127)\n"
)


class Refused(Exception):
    """The lab will not run, or will not mark, and says why."""


def _start(pid) -> int:
    with open(f"/proc/{pid}/stat", encoding="utf-8", errors="replace") as handle:
        return int(handle.read().rpartition(")")[2].split()[19])


def identity() -> tuple:
    """(pid namespace inode, pid, start ticks) through /proc/self; refused when /proc is not this namespace's."""
    seen = int(os.readlink("/proc/self"))
    if seen != os.getpid():
        raise Refused(f"identity: /proc/self is {seen} but getpid() is {os.getpid()}: /proc is another pid namespace's")
    return os.stat("/proc/self/ns/pid").st_ino, seen, _start("self")


def mount() -> str:
    with open("/proc/self/mountinfo", encoding="utf-8") as handle:
        for line in handle:
            left, _, right = line.partition(" - ")
            if right.split()[:1] == ["cgroup2"]:
                return left.split()[4]
    raise Refused("no cgroup2 mount in /proc/self/mountinfo")


def own() -> str:
    """This process's cgroup v2 directory (the `0::` line under the cgroup2 mount)."""
    with open("/proc/self/cgroup", encoding="utf-8") as handle:
        for line in handle:
            if line.startswith("0::"):
                return os.path.join(mount(), line[3:].strip().lstrip("/")).rstrip("/") or "/"
    raise Refused("no 0:: line in /proc/self/cgroup")


def name(ident, nonce=None) -> str:
    return "bga-lab-{}-{}-{}-{}".format(*ident, nonce or secrets.token_hex(4))


def members(cg) -> list:
    try:
        with open(os.path.join(cg, "cgroup.procs"), encoding="utf-8") as handle:
            return [int(p) for p in handle.read().split()]
    except OSError as e:
        if e.errno in GONE:
            return []
        raise


def populated(cg) -> bool:
    with open(os.path.join(cg, "cgroup.events"), encoding="utf-8") as handle:
        return "populated 1" in handle.read()


def present(cg, files=FILES) -> list:
    """The core files missing from `cg` (5.14+ has every one)."""
    return [f for f in files if not os.path.exists(os.path.join(cg, f))]


def spawn(cg, argv, ack_fd=None, **popen):
    """Popen `argv` born inside `cg`, or refused `shim_join` without the shim's ack; the caller holds a section."""
    r, w = os.pipe()
    if ack_fd is not None and ack_fd != w:
        if r == ack_fd:
            r, old = os.dup(r), r
            os.close(old)
        os.dup2(w, ack_fd, inheritable=False)
        os.close(w)
        w = ack_fd
    try:
        proc = subprocess.Popen(
            [sys.executable, "-I", "-S", "-c", SHIM, str(cg), str(w), *argv], pass_fds=(w,), **popen
        )
    finally:
        os.close(w)
    got, end = b"", time.monotonic() + 30
    try:
        while time.monotonic() < end:
            if select.select([r], [], [], max(0.0, end - time.monotonic()))[0]:
                chunk = os.read(r, 64)
                if not chunk:
                    break
                got += chunk
    finally:
        os.close(r)
    if got != b"joined":
        with contextlib.suppress(OSError):
            proc.kill()
        proc.wait()
        raise Refused(f"shim_join: no ack from the shim joining {cg} (rc {proc.returncode})")
    return proc


def kill(cg, bound: float) -> list:
    """cgroup.kill, then `populated 0` within `bound` s: [] when empty, else the members left."""
    try:
        with open(os.path.join(cg, "cgroup.kill"), "w", encoding="utf-8") as handle:
            handle.write("1")
        fd = os.open(os.path.join(cg, "cgroup.events"), os.O_RDONLY | os.O_CLOEXEC)
    except OSError as e:
        if e.errno in GONE:
            return []
        raise
    try:
        poller, end = select.poll(), time.monotonic() + bound
        poller.register(fd, select.POLLPRI)
        while b"populated 1" in os.pread(fd, 4096, 0):
            left = end - time.monotonic()
            if left <= 0:
                return members(cg) or [0]
            poller.poll(left * 1000)
        return []
    finally:
        os.close(fd)


def remove(cg, bound: float = 5.0, pause=None) -> list:
    """kill, wait, rmdir; on EBUSY again, until `bound` s: [] when gone, else the members left (`unreaped`)."""
    end = time.monotonic() + bound
    while True:
        left = kill(cg, max(0.0, end - time.monotonic()))
        if left:
            return left
        if pause:
            pause()
        try:
            os.rmdir(cg)
            return []
        except OSError as e:
            if e.errno in GONE:
                return []
            if e.errno != errno.EBUSY or time.monotonic() > end:
                return members(cg) or [0]


def remove_tree(top, bound: float = 5.0, pause=None) -> list:
    """Every child cgroup of `top`, then `top`: the members left, [] when all are gone."""
    left = []
    with contextlib.suppress(FileNotFoundError):
        for entry in sorted(os.listdir(top)):
            path = os.path.join(top, entry)
            if os.path.isdir(path):
                left += remove(path, bound, pause)
    return left or remove(top, bound, pause)


def probe(parent, ident, hide=()) -> None:
    """mkdir, the core files, a throwaway shim's join, `populated 0`, rmdir: any failure refuses, the step named."""
    cg = os.path.join(parent, name(ident, "p" + secrets.token_hex(4)))
    step = "mkdir"
    try:
        os.mkdir(cg)
        step = "files"
        missing = present(cg) + [f for f in hide if f in FILES]
        if missing:
            raise Refused(f"cgroup probe: {cg} has no {', '.join(missing)}: kernel {os.uname().release} (5.14+ needed)")
        step = "join"
        spawn(cg, [sys.executable, "-I", "-S", "-c", "pass"]).wait()
        step = "populated"
        if kill(cg, 1.0):
            raise Refused(f"cgroup probe: {cg} still populated after cgroup.kill")
        step = "rmdir"
        os.rmdir(cg)
    except OSError as e:
        with contextlib.suppress(OSError):
            os.rmdir(cg)
        raise Refused(f"cgroup probe: {step} {cg}: [Errno {e.errno}] {e.strerror}") from None
    except Refused as why:
        with contextlib.suppress(OSError):
            remove(cg, 1.0)
        if step == "join":
            raise Refused(f"cgroup probe: join {cg}: {why}") from None
        raise


def owner(entry, ident):
    """`alive`, `dead`, `other pid namespace` or None (not a lab's name) for a bga-lab-* name."""
    found = NAME.match(entry)
    if not found:
        return None
    ns, pid, start = (int(found[i]) for i in (1, 2, 3))
    if ns != ident[0]:
        return "other pid namespace"
    try:
        return "alive" if _start(pid) == start else "dead"
    except (OSError, ValueError, IndexError):
        return "dead"


def _flock(fd, wait: float) -> None:
    end = time.monotonic() + wait
    while True:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except BlockingIOError:
            if time.monotonic() > end:
                raise Refused("sweep: another sweep holds the parent cgroup's lock") from None
            time.sleep(0.02)


def _mine(path) -> bool:
    return os.geteuid() == 0 or os.stat(path).st_uid == os.geteuid()


def sweep_one(path, stuck_s: float = 1.0) -> str:
    try:
        if not _mine(path):
            return f"left: owned by uid {os.stat(path).st_uid}"
        for entry in sorted(os.listdir(path)):
            child = os.path.join(path, entry)
            if os.path.isdir(child) and remove(child, stuck_s):
                return f"stuck: {entry} populated {stuck_s:g} s after cgroup.kill"
        if remove(path, stuck_s):
            return "stuck: populated after cgroup.kill"
        return "removed"
    except OSError as e:
        if e.errno in GONE:
            return "already swept"
        return f"left: [Errno {e.errno}] {e.strerror}"


def sweep(parent, ident, wait: float = 10.0, only=None) -> list:
    """[(name, verdict)] for every bga-lab-* under `parent` whose owner is not alive, under the parent's flock."""
    try:
        fd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    except OSError as e:
        return [(parent, f"left: [Errno {e.errno}] {e.strerror}")]
    out = []
    try:
        _flock(fd, wait)
        for entry in sorted(os.listdir(parent)):
            state = owner(entry, ident) if only in (None, entry) else None
            if state in ("dead", "other pid namespace"):
                path = os.path.join(parent, entry)
                out.append((entry, sweep_one(path) if state == "dead" else f"left: {state}"))
    finally:
        os.close(fd)
    return out


def sweep_controls(ident, root=CONTROL_ROOT) -> list:
    """The dead owners' /tmp/bga-lab-* control dirs, removed; the rest named."""
    out = []
    for entry in sorted(os.listdir(root)):
        path = os.path.join(root, entry)
        if owner(entry, ident) == "dead":
            try:
                if not _mine(path):
                    out.append((entry, f"left: owned by uid {os.stat(path).st_uid}"))
                    continue
                shutil.rmtree(path)
                out.append((entry, "removed"))
            except OSError as e:
                out.append((entry, "already swept" if e.errno in GONE else f"left: {e.strerror}"))
    return out


def sweep_path(path, ident) -> list:
    """`--sweep PATH`: a bga-lab-* dir alone, or the bga-lab-* children of PATH; never its own cgroup or an ancestor."""
    path, mine = os.path.realpath(path), os.path.realpath(own())
    if NAME.match(os.path.basename(path)):
        if mine == path or mine.startswith(path + os.sep):
            raise Refused(f"--sweep {path}: the sweep runs inside it")
        return sweep(os.path.dirname(path), ident, only=os.path.basename(path))
    return sweep(path, ident)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="tools.vcpu.runcg", description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--sweep", nargs="?", const="", required=True, metavar="CGROUP")
    a = ap.parse_args(argv)
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    try:
        ident = identity()
        rows = sweep_path(a.sweep or own(), ident) + sweep_controls(ident)
    except Refused as why:
        print(f"sweep: {why}", file=sys.stderr)
        return 2
    for entry, verdict in rows:
        print(f"{entry}: {verdict}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
