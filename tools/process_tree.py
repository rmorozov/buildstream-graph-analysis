"""UX-2431: which processes belong to a capture, and their end: frozen whole before the first SIGKILL, so none forks away.

`adopt_orphans` makes this process their subreaper: one whose parent died, or that called setpgrp or setsid, is still a
descendant here. A member is `(pid, start)`, and its start time is read again right before each signal. Where /proc is
another pid namespace's, `scan` is empty: only the caller's process groups are signalled."""

import contextlib
import ctypes
import errno
import functools
import os
import re
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterable
from typing import NamedTuple, Optional

PR_SET_CHILD_SUBREAPER, PR_GET_CHILD_SUBREAPER = 36, 37
INTERPRETER = re.compile(rb"(^|/)((platform-)?python[^/]*|pypy[^/]*|[a-z]*sh)$")
MNT_DETACH, UMOUNT_NOFOLLOW = 2, 8
CONNECTION = re.compile(rb"^fuse_connection:\s*(\d+)", re.M)  # in the fdinfo of `/dev/fuse`, on a new kernel
ROUNDS_S = 5.0
TERM_S = 2.0
KILLED_S = 1.0
UNSEEN_LOOKS = 3  # how often the kill step looks again for one that was gone before its row was read

LIBC = ctypes.CDLL(None)  # loaded before any handler needs it

#: The pids this process started in a session of their own, which `reap` leaves to their `Popen`.
_STARTED: set = set()
_STARTING: list = []  # not empty while one may exist and not be in `_STARTED` yet


class Row(NamedTuple):
    ppid: int
    sid: int
    state: str
    threads: int
    start: int
    name: str

    @property
    def dead(self) -> bool:
        return self.state == "X" or (self.state == "Z" and self.threads <= 1)  # a Z's other threads may still run


def adopt_orphans(on: bool) -> bool:
    """Whether this process was a subreaper before; it is one from here iff `on`."""
    before = ctypes.c_int(0)
    LIBC.prctl(PR_GET_CHILD_SUBREAPER, ctypes.byref(before), 0, 0, 0)
    LIBC.prctl(PR_SET_CHILD_SUBREAPER, int(on), 0, 0, 0)
    return bool(before.value)


def started(popen: Callable, *args, **kwargs):
    """`popen(...)`'s child, which gets its own session and is never `reap`'s, whichever thread starts it."""
    _STARTING.append(None)
    try:
        proc = popen(*args, **kwargs)
        _STARTED.add(getattr(proc, "pid", None))
        return proc
    finally:
        _STARTING.pop()


def quiet_start(thread: threading.Thread) -> None:
    """UX-2964: `thread` started with the owner's signals blocked in it for good, so the kernel gives none to a thread that
    only wakes the main one at its next poll. Keep `thread` where it is stopped first: a handler may raise as this ends."""
    before = signal.pthread_sigmask(signal.SIG_BLOCK, (signal.SIGHUP, signal.SIGINT, signal.SIGTERM))
    try:
        thread.start()
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, before)


_UNBLOCKED = """import os, signal, sys
for name in ("SIGPIPE", "SIGXFSZ"):
    signal.signal(getattr(signal, name), signal.SIG_DFL)
signal.pthread_sigmask(signal.SIG_UNBLOCK, (signal.SIGHUP, signal.SIGINT, signal.SIGTERM))
os.execvp(sys.argv[1], sys.argv[1:])"""


def unblocked(argv: list) -> list:
    """`argv` for a child that a `quiet_start` thread starts, which inherits the block: the same pid, with none."""
    return [sys.executable, "-I", "-S", "-c", _UNBLOCKED, *argv]


@functools.lru_cache(maxsize=4)
def _proc_is_ours(pid: int) -> bool:
    try:
        return os.readlink("/proc/self") == str(pid)
    except OSError:
        return False


def _row(path: str) -> Optional[Row]:
    """The stat row at `path`, None once it is gone; any other error (no free descriptor) is raised, never read as gone."""
    try:
        with open(path, "rb") as handle:
            head, _, tail = handle.read().rpartition(b")")
    except (FileNotFoundError, ProcessLookupError):
        return None
    word = tail.split()
    name = head.partition(b"(")[2].decode("utf-8", "replace")
    return Row(int(word[1]), int(word[3]), word[0].decode(), int(word[17]), int(word[19]), name)


def identity(pid: int) -> Optional[tuple]:
    row = _row(f"/proc/{pid}/stat") if _proc_is_ours(os.getpid()) else None
    return None if row is None or row.dead else (pid, row.start)


def alive(member: tuple) -> bool:
    """Whether `member` still runs; one that cannot be read may."""
    try:
        return identity(member[0]) == member
    except OSError:
        return True


def answers(member: tuple) -> bool:
    """Whether `member` runs and is not stopped: one that is hears nothing but a SIGCONT. A tracer's stop (`t`) is a moment."""
    return state(member) not in ("", "T")


def state(member: tuple) -> str:
    """`member`'s letter in its stat row; "" once it is gone or dead, "?" when it cannot be read."""
    try:
        row = _row(f"/proc/{member[0]}/stat")
    except OSError:
        return "?"
    return row.state if row is not None and not row.dead and row.start == member[1] else ""


def disposes(pid: int, sig: int, how: str) -> bool:
    """Whether `sig` is in `pid`'s `how` mask: `SigCgt`, it has a handler, or `SigIgn`; one that is gone has neither."""
    with contextlib.suppress(OSError):
        with open(f"/proc/{pid}/status", encoding="utf-8", errors="replace") as handle:
            mask = next((line.split()[1] for line in handle if line.startswith(f"{how}:")), "0")
        return bool(int(mask, 16) >> (sig - 1) & 1)
    return False


def carries(pid: int, script: str, mark: str) -> bool:
    """Whether `pid` is an interpreter running `script`, or what one became by exec: `mark` (`NAME=value`) and its own pid
    are in its environment. What it starts, a daemon of the user's too, inherits the mark under another pid."""
    with contextlib.suppress(OSError):
        with open(f"/proc/{pid}/cmdline", "rb") as handle:
            if handle.read().split(b"\0")[1:2] == [os.fsencode(script)]:
                return True
        with open(f"/proc/{pid}/environ", "rb") as handle:
            return os.fsencode(f"{mark}:{pid}") in handle.read().split(b"\0")
    return False


def words(pid: int) -> list:
    """`pid`'s command line."""
    with contextlib.suppress(OSError), open(f"/proc/{pid}/cmdline", "rb") as handle:
        return handle.read().split(b"\0")[:-1]
    return []


def runs(pid: int, script: str) -> bool:
    """Whether `pid` is an interpreter running a file whose path ends in `script`; a `#!` line may give it one option."""
    by, *given = words(pid)[:3] or [b""]
    if not INTERPRETER.search(by):
        return False
    if given and given[0].startswith(b"-") and not given[0].endswith(b"c"):  # what follows a `-c` is a program
        del given[0]
    return any(word.endswith(os.fsencode(script)) for word in given[:1])


def has(pid: int, entry: str) -> bool:
    """Whether `entry` (`NAME=value`) is in the environment `pid` was started with."""
    with contextlib.suppress(OSError), open(f"/proc/{pid}/environ", "rb") as handle:
        return os.fsencode(entry) in handle.read().split(b"\0")
    return False


def ancestor(pid: int, name: str) -> tuple:
    """`(process, rest)` of `name=process:rest` in the environment `pid` was started with, while it is above `pid`; else
    `(None, "")`."""
    with contextlib.suppress(OSError, ValueError):
        start = os.fsencode(f"{name}=")
        with open(f"/proc/{pid}/environ", "rb") as handle:
            value = next((entry[len(start) :] for entry in handle.read().split(b"\0") if entry.startswith(start)), b"0")
        named, _, rest = value.partition(b":")
        above = parent(pid)
        while above and above != int(named):
            above = parent(above)
        if above:
            return above, os.fsdecode(rest)
    return None, ""


def parent(pid: int) -> Optional[int]:
    row = _row(f"/proc/{pid}/stat")
    return None if row is None else row.ppid


def scan() -> dict:
    """`{pid: Row}` of every process, zombies too."""
    return _scanned()[0]


def _scanned() -> tuple:
    """`scan`'s rows, and whether each pid listed still had a row to read."""
    if not _proc_is_ours(os.getpid()):
        return {}, True
    listed = [int(name) for name in os.listdir("/proc") if name.isdigit()]
    rows = {pid: row for pid in listed if (row := _row(f"/proc/{pid}/stat"))}
    return rows, len(rows) == len(listed)


def below(rows: dict, root: int, known: Iterable = ()) -> set:
    """The pids under `root`, through any process but a `known` one."""
    kids: dict = {}
    for pid, row in rows.items():
        kids.setdefault(row.ppid, []).append(pid)
    found, queue = set(), list(kids.get(root, ()))
    while queue:
        pid = queue.pop()
        if pid not in found and (pid, rows[pid].start) not in known:
            found.add(pid)
            queue += kids.get(pid, ())
    return found


def of_build(rows: dict, leader: Optional[int], builds: Iterable = ()) -> set:
    """The pids of `leader`'s session and of each `(pid, start)` build's tree and session. `leader` is unreaped, so its
    number is its own; a build whose number has another start time is skipped, as is a stranger in a dead one's session."""
    ours, found = below(rows, os.getpid()), set()
    if leader is not None:
        found |= {pid for pid, row in rows.items() if leader in (pid, row.sid)}
    for pid, start in builds:
        if pid not in rows:
            found |= {one for one in ours if rows[one].sid == pid}
        elif rows[pid].start == start:
            found |= {pid} | below(rows, pid) | {one for one, row in rows.items() if row.sid == pid}
    return found


def unattended(rows: dict, sessions: Iterable) -> set:
    """The pids of each `(leader, capture)` session, members both, whose capture is gone or stopped, as `kill` does first:
    until then that capture ends it, and what its script started in a session of its own it spares."""
    ours, found = below(rows, os.getpid()), set()
    for (pid, start), (capture, began) in sessions:
        at, row = rows.get(capture), rows.get(pid)
        gone = at is None or at.start != began or at.dead or at.state in "Tt"
        if gone and (row is None or row.start == start):
            found |= {one for one in rows if rows[one].sid == pid and (row is not None or one in ours)}
    return found


def living(rows: dict, pids: Iterable, known: Iterable = ()) -> set:
    """`pids` as `(pid, start)` members: never this process, a dead one or a `known` one."""
    found = {(pid, rows[pid].start) for pid in pids if pid != os.getpid() and not rows[pid].dead}
    return found - set(known)


def send(member: tuple, sig: int) -> bool:
    """Whether `sig` went to exactly `member`: by pidfd, or by number where none is to be had (an old Python or kernel, a
    seccomp profile, no free descriptor); either way its start time is read again just before."""
    fd = None
    with contextlib.suppress(AttributeError, OSError):
        fd = os.pidfd_open(member[0])
    if fd is not None:
        try:
            if identity(member[0]) != member:
                return False
            signal.pidfd_send_signal(fd, sig)
            return True
        except ProcessLookupError:
            return False
        except (AttributeError, OSError):
            pass  # by number, below
        finally:
            os.close(fd)
    try:
        if identity(member[0]) != member:
            return False
        os.kill(member[0], sig)
        return True
    except OSError:
        return False


def _halted(member: tuple) -> bool:
    """Whether no thread of `member` can fork before it is continued; one that is gone has none. A lone one in D (a vfork
    whose child is stopped) counts: the kernel's fork gives up while a signal, here the SIGSTOP, is pending."""
    try:
        if identity(member[0]) != member:
            return True
        threads = [_row(f"/proc/{member[0]}/task/{tid}/stat") for tid in os.listdir(f"/proc/{member[0]}/task")]
    except (FileNotFoundError, ProcessLookupError):
        return True
    except OSError:
        return False
    states = {row.state for row in threads if row is not None}
    return states <= set("TtZX") or (len(threads) == 1 and states == {"D"})


def _fuse_mounts() -> dict:
    """`{device: [mount point, ...]}` of the FUSE mounts in our namespace that no later mount covers."""
    top: dict = {}
    with contextlib.suppress(OSError), open("/proc/self/mountinfo", "rb") as handle:
        for line in handle:
            words, _, kind = line.partition(b" - ")
            at = re.sub(rb"\\([0-7]{3})", lambda code: bytes([int(code[1], 8)]), words.split()[4])
            top[at] = (words.split()[2], kind.split(b" ")[0].partition(b".")[0] in (b"fuse", b"fuseblk"))
    found: dict = {}
    for at, (device, fuse) in top.items():
        if fuse:
            found.setdefault(device, []).append(at)
    return found


def _served(member: tuple, mounts: dict) -> set:
    """The `mounts` that `member` serves: the connection of its `/dev/fuse`, or on a kernel that does not say which, the
    one mount point in its command line."""
    found: set = set()
    with contextlib.suppress(OSError):
        for name in os.listdir(f"/proc/{member[0]}/fd"):
            with contextlib.suppress(OSError):
                if os.readlink(f"/proc/{member[0]}/fd/{name}") != "/dev/fuse":
                    continue
                with open(f"/proc/{member[0]}/fdinfo/{name}", "rb") as handle:
                    said = CONNECTION.search(handle.read())
                if said:
                    found.update(mounts.get(b"0:" + said[1], ()))
                    continue
                given = words(member[0])
                named = {at for points in mounts.values() for at in points if at in given}
                found |= named if len(named) == 1 else set()
    return found


def _is_dead(point: bytes, dead: list) -> None:
    """Into `dead` when its server is gone: a mount that answers is another's. `stat` may answer from a cache."""
    try:
        os.statvfs(point)
    except OSError as error:
        if error.errno == errno.ENOTCONN:
            dead.append(point)


def _unmount(points: Iterable) -> None:
    """Each of `points` whose server is gone. Asked beside this thread: one who holds the connection and does not read it
    keeps the question for ever."""
    dead: list = []
    asked = [threading.Thread(target=_is_dead, args=(point, dead), daemon=True) for point in points]
    for thread in asked:
        quiet_start(thread)
    deadline = time.monotonic() + KILLED_S
    for thread in asked:
        thread.join(max(0.0, deadline - time.monotonic()))
    for point in list(dead):
        if LIBC.umount2(point, MNT_DETACH | UMOUNT_NOFOLLOW) != 0:
            _unmount_as_user(point)


def _unmount_as_user(point: bytes) -> None:
    for name in ("fusermount3", "fusermount"):  # set-uid, for the user who mounted it
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            argv, no = [name, "-u", "-z", "--", os.fsdecode(point)], subprocess.DEVNULL
            done = subprocess.run(argv, timeout=KILLED_S, start_new_session=True, stdin=no, stdout=no, stderr=no)
            if done.returncode == 0:
                return


def kill(members: Callable[[dict], set]) -> set:
    """SIGSTOP each of `members(rows)` until every one was seen halted and a scan begun after that found no new one, and
    none of theirs that died while it ran, which may have forked behind it. Then SIGKILL them all, and unmount what a FUSE
    server among them left mounted; those found."""
    frozen, refused, dead, settled = set(), set(), set(), False
    looks, heirs = UNSEEN_LOOKS, (os.getpid(), 1)
    deadline = time.monotonic() + ROUNDS_S
    while time.monotonic() < deadline:
        try:
            rows, whole = _scanned()
            new = members(rows) - frozen
        except OSError:  # no free descriptor for /proc
            time.sleep(0.05)
            continue
        above = {pid for pid, _start in frozen}.union(heirs)  # a dead one of another's is no kin
        died = {(pid, row.start) for pid, row in rows.items() if row.dead and row.ppid in above} - dead
        if settled and not new and not died:
            looks -= 1  # one that left no row may have been kin: the machine's other work never lets that end
            if whole or not looks:
                break
        dead |= died
        refused |= {member for member in new if not send(member, signal.SIGSTOP)}
        frozen |= new
        moving = [member for member in frozen - refused if not _halted(member)]
        for member in moving:  # a stop of its own capture may have continued it
            send(member, signal.SIGSTOP)
        settled = not moving
        if not settled:
            time.sleep(0.001)
    mounts = _fuse_mounts()
    served = {member: points for member in frozen if mounts and (points := _served(member, mounts))}
    for member in frozen:
        send(member, signal.SIGKILL)
    deadline = time.monotonic() + KILLED_S
    while any(map(alive, served)) and time.monotonic() < deadline:
        time.sleep(0.002)
    _unmount(set().union(*(points for member, points in served.items() if not alive(member))))
    return frozen


def reap(known: Iterable = ()) -> None:
    """Wait for each zombie this process adopted, by its pid. One in our own session, `started` by us or `known` from
    before may have a waiter of its own, so it is left."""
    rows, me = scan(), os.getpid()
    if _STARTING or me not in rows:
        return
    for pid, row in rows.items():
        adopted = row.ppid == me and row.sid != rows[me].sid and pid not in _STARTED and (pid, row.start) not in known
        if adopted and row.dead:
            with contextlib.suppress(OSError):
                os.waitpid(pid, os.WNOHANG)


def _names(members: Iterable, names: dict) -> str:
    return ", ".join(sorted(f"{names.get(member, '?')} ({member[0]})" for member in members))


def end(members: Callable[[dict], set], tick: Callable = lambda: None, told: bool = True) -> None:
    """SIGTERM and SIGCONT to each of `members(rows)`, `TERM_S`, then `kill`; `told`: stderr names what is gone, and what
    is not."""
    names: dict = {}

    def now(rows: dict) -> set:
        found = members(rows)
        names.update({member: rows[member[0]].name for member in found})
        return found

    left = now(scan())
    if not left:
        return
    for member in left:
        send(member, signal.SIGTERM)
        send(member, signal.SIGCONT)
    deadline = time.monotonic() + TERM_S
    while now(scan()) and time.monotonic() < deadline:
        tick()
        time.sleep(0.02)
    kill(now)
    deadline = time.monotonic() + KILLED_S
    while (still := {member for member in names if alive(member)}) and time.monotonic() < deadline:
        time.sleep(0.02)
    if told and (gone := set(names) - still):
        print(f"bga: ended what the capture had left running: {_names(gone, names)}", file=sys.stderr)
    if told and still:
        print(f"bga: could not end what the capture left running: {_names(still, names)}", file=sys.stderr)
