"""UX-3752: the files a capture writes beside each other are one build's at any instant, a `SIGKILL` included.

`lock` refuses a second capture that names one of them. `Earlier.set_aside`, the last step before the build, renames what
an earlier capture left there to `<name>.bga-earlier`; `Earlier.settle`, once it is known whether one began, renames all of
it back or removes it. The earlier report stays aside until this one's is written (`drop`)."""

import contextlib
import errno
import functools
import hashlib
import itertools
import os
import re
import socket
import stat
from collections.abc import Iterable
from typing import Callable, Optional

SUFFIX = ".bga-earlier"
_ASIDE_RE = re.compile(
    r"(.*)" + re.escape(SUFFIX) + r"(?:-[1-9]\d{0,2})?", re.S
)  # a date after it is a user's own copy

#: Beside `<output>`, whether or not a flag asked for it: every name a capture gives a file of its own there.
SIDECARS = (
    ".diagnostics.jsonl",
    ".jobserver_ledger.jsonl",
    ".jobserver_status.json",
    ".jobserver_broker_status.json",
)

#: A set aside keeps its bytes on the disk the new log needs: a file is not kept where less than this many times its size
#: is left free.
ROOM = 2

_locks: list = []


class AnotherCapture(Exception):
    """Another capture writes one of the files this one names."""


def _own_name(path: str) -> str:
    """`path` with each link before its last name followed, and `..` as the kernel reads it."""
    where, name = os.path.split(os.path.join(os.getcwd(), path))
    return os.path.join(os.path.realpath(where), name)


def _links(path: str) -> set:
    """The own name of `path` and of each link it leads through."""
    seen: set = set()
    while os.path.islink(path) and (name := _own_name(path)) not in seen:
        seen.add(name)
        path = os.path.join(os.path.dirname(name), os.readlink(name))
    return seen


def lock(names: Iterable[Optional[str]], anew: Iterable[Optional[str]] = ()) -> None:
    """Hold each of `names` until `releasing`'s `main` returns or this process ends, else `AnotherCapture`; a link at one of
    `anew` is replaced, so its name alone.

    An abstract socket's name: gone with its process, on no filesystem, and there for a directory not made yet. It is
    seen inside one network namespace alone, and a host that has none locks nothing."""
    named, anew = [name for name in names if name], [name for name in anew if name]
    ours = {os.path.realpath(name) for name in (*named, *anew) if is_callers(name)}
    # each link's own name too, for one made anew takes its place; `/dev/stdout` is each capture's own
    links = {link for name in named if not is_callers(name) for link in _links(name)}
    links |= {_own_name(name) for name in anew if not is_callers(name)}
    for path in sorted({os.path.realpath(name) for name in named} | links | ours):
        if os.path.exists(path) and not (os.path.isfile(path) or os.path.isdir(path)):
            continue  # a device: `/dev/null` is anyone's
        held = None
        try:
            held = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            held.bind(b"\0bga-capture-" + hashlib.sha256(os.fsencode(path)).hexdigest().encode())
        except OSError as error:
            if held is not None:
                held.close()
            if error.errno == errno.EADDRINUSE and path not in ours:  # captures may share one `>> ci.log`
                raise AnotherCapture(
                    f"another capture that is running writes {path}. Nothing was changed. Wait for it, or name another place."
                ) from None
        else:
            _locks.append(held)


def releasing(main: Callable) -> Callable:
    """`main(argv)`, which gives up at its end what `lock` took in it."""

    @functools.wraps(main)
    def run(argv=None):
        before = len(_locks)
        try:
            return main(argv)
        finally:
            while len(_locks) > before:
                _locks.pop().close()

    return run


def is_callers(path: str) -> bool:
    """Whether `path` is a file this process has open: `/dev/stdout` or `/dev/fd/9` finds the caller's under any name."""
    for fd in range(3) if not os.path.isdir("/proc/self/fd") else map(int, os.listdir("/proc/self/fd")):
        with contextlib.suppress(OSError):
            if os.path.samestat(os.stat(path), os.fstat(fd)):
                return True
    return False


def _no_room(path: str) -> bool:
    try:
        disk = os.statvfs(path)
    except OSError:
        return False
    return disk.f_bavail * disk.f_frsize < ROOM * os.path.getsize(path)


def _asides(paths: Iterable[str]) -> dict:
    """`{path: every file set aside for it}`, a killed capture's too; each directory is read once."""
    beside: dict = {}
    for path in paths:
        beside.setdefault(os.path.dirname(path), {})[os.path.basename(path)] = []
    for where, wanted in beside.items():
        with contextlib.suppress(OSError):
            for name in sorted(os.listdir(where)):
                if (found := _ASIDE_RE.fullmatch(name)) and found[1] in wanted:
                    wanted[found[1]].append(os.path.join(where, name))
    return {path: beside[os.path.dirname(path)][os.path.basename(path)] for path in paths}


def base_of(name: str) -> str:
    """The name that `name` was set aside from, or itself."""
    found = _ASIDE_RE.fullmatch(name)
    return found[1] if found else name


def _remove(path: str) -> None:
    try:
        os.unlink(path)
    except OSError:
        with contextlib.suppress(OSError):
            os.truncate(path, 0)


def _made_like(path: str, old: os.stat_result) -> None:
    """An empty file with the owner and the rights of `old`, as one written in place would have kept them."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC, 0o600)
    try:
        with contextlib.suppress(OSError):
            os.fchown(fd, old.st_uid, old.st_gid)
        os.fchmod(fd, stat.S_IMODE(old.st_mode))
    finally:
        os.close(fd)


def drop(path: str) -> None:
    """What was set aside for `path`, now that this capture's own is there."""
    path = os.path.realpath(path)
    for aside in _asides([path])[path]:
        _remove(aside)


def aside_of(path: str) -> Optional[str]:
    """The newest file set aside for `path`."""
    path = os.path.realpath(path)
    return max(_asides([path])[path], key=lambda name: (len(name), name), default=None)


class Earlier:
    """What an earlier capture left at the names of this one.

    `names` are written through a link, so what one leads to is moved; `anew` are the run directory's and a script's log,
    where the link itself is. `whole` keeps its file, with its owner, links and rights; each of `again` its owner and
    rights; and `report` stays aside past `settle`."""

    def __init__(self, names: Iterable, anew: Iterable[str], whole: str, report: Optional[str], again: Iterable = ()):
        self.again = {os.path.realpath(name) for name in again if name}
        self.whole, self.anew = os.path.realpath(whole), [_own_name(name) for name in anew]
        self.report = os.path.realpath(report) if report else None
        self.paths = list(
            dict.fromkeys([os.path.realpath(name) for name in [whole, report, *names, *self.again] if name] + self.anew)
        )
        self.moved: dict = {}
        self.stayed: set = set()
        self.emptied: list = []

    def set_aside(self) -> None:
        """Every one that is there, under one suffix that no earlier set has. One that may not be moved stays."""
        there, found = [path for path in self.paths if self._movable(path)], _asides(self.paths)
        taken = {aside[len(path) :] for path, asides in found.items() for aside in asides}
        suffix = next(end for n in itertools.count(1) if (end := SUFFIX if n == 1 else f"{SUFFIX}-{n}") not in taken)
        for path in there:
            with contextlib.suppress(OSError):  # a full name, a mount, a directory of another's
                os.rename(path, path + suffix)
                self.moved[path] = path + suffix
                if path in self.again:
                    _made_like(path, os.stat(path + suffix))
        for path, aside in sorted(self.moved.items(), key=lambda pair: -os.lstat(pair[1]).st_size):
            if path != self.report and path not in self.anew and os.stat(aside).st_nlink == 1 and _no_room(aside):
                with contextlib.suppress(OSError):
                    os.truncate(aside, 0)
                    self.emptied.append(path)
        self.stayed = {path for path in self.paths if self._holds(path)}

    def _movable(self, path: str) -> bool:
        try:
            found = os.lstat(path)
        except OSError:
            return False
        if is_callers(path):
            return False
        if path in self.anew:
            return stat.S_ISREG(found.st_mode) or stat.S_ISLNK(found.st_mode)
        # one read-only on purpose is written to by no capture, so moved by none
        return stat.S_ISREG(found.st_mode) and found.st_size > 0 and os.access(path, os.W_OK)

    @staticmethod
    def _holds(path: str) -> bool:
        return os.path.isfile(path) and os.path.getsize(path) > 0

    def settle(self, began: bool, ran: bool = False) -> Optional[str]:
        """Where a build began, before a book of this capture is copied out; else after. `ran`: a script did, and bga saw no
        build in it: what this run left then stands alone, and the earlier files stay aside; said in the answer."""
        if began:
            if (aside := self.moved.pop(self.whole, None)) is not None:
                with contextlib.suppress(OSError):
                    os.truncate(aside, 0)
                    os.replace(aside, self.whole)
            for path, asides in _asides(self.paths).items():
                for aside in asides if path != self.report else ():
                    _remove(aside)
            return None
        if ran and any(self._holds(path) for path in self.paths if path not in self.stayed):
            kept = ", ".join(sorted(self.moved.values()))
            return f"bga saw no build in this run, so an earlier capture's files stay aside: {kept}" if kept else None
        for path, aside in self.moved.items():
            with contextlib.suppress(OSError):
                os.replace(aside, path)
        return None
