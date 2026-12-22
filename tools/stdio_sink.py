"""UX-1931: stdout and stderr over a raw layer that turns quiet for good once its reader or its disk is gone.

`install` rebuilds both; the buffered and text layers, `fileno()`, `isatty()` and the interpreter's exit flush work as
before, but no write raises: EIO, EPIPE, ENOSPC and any other refusal make the stream quiet, EAGAIN and EINTR wait.
A write waits `STALL_S` for a reader that stopped reading, then the stream is quiet too: while the owner is `stopping` the
build, once a signal arrives during a write that is stuck, or on a file already `stalled`. `lost()` names what cut stdout
short: a refusal by a file or disk, never a reader that left (EPIPE, a hung-up terminal)."""

import errno
import io
import os
import select
import sys
import time
import types
from typing import Any, Optional

STALL_S = 2.0
_CHUNK = select.PIPE_BUF  # a pipe with room takes this much without blocking
_NOBODY = types.SimpleNamespace(stopping=False, seen=(), stalled=set())


def _own_description(fd: int) -> int:
    """A terminal takes a blocking write whole, however little room it has: ours is its own, non-blocking description, so
    no other process sees the flag. `fd` itself when it cannot be opened again."""
    try:
        own = os.open(f"/proc/self/fd/{fd}", os.O_WRONLY | os.O_NONBLOCK | os.O_NOCTTY)
    except OSError:
        return fd
    if os.fstat(own).st_rdev == os.fstat(fd).st_rdev:
        return own
    os.close(own)
    return fd


class Quiet(io.FileIO):
    def __init__(self, fd: int, owner: Any = _NOBODY):
        super().__init__(fd, "wb", closefd=False)
        self.owner, self.refused, self.tty = owner, None, super().isatty()
        self.out = _own_description(fd) if self.tty else fd
        info = os.fstat(fd)
        self.file = info.st_dev, info.st_ino
        self.kept = False  # the stream replaced holds bytes its descriptor refused

    def isatty(self) -> bool:
        return self.tty and self.refused is None

    def release(self) -> None:
        out, self.out = self.out, self.fileno()
        if out != self.out:
            os.close(out)

    def write(self, data) -> int:
        view = memoryview(data).cast("B")
        done, before, stuck = 0, len(self.owner.seen), None
        poll = select.poll()  # one per write: two threads may not share a poll
        poll.register(self.out, select.POLLOUT)
        while self.refused is None and done < len(view):
            try:
                if poll.poll(250):
                    done, stuck = done + os.write(self.out, view[done : done + _CHUNK]), None
                    continue
            except BlockingIOError:
                time.sleep(0.05)  # room for less than this write needs
            except OSError as error:
                self.refused = error.errno or errno.EIO
                break
            hurried = self.owner.stopping or len(self.owner.seen) != before or self.file in self.owner.stalled
            stuck = (stuck or time.monotonic()) if hurried else None
            if stuck is not None and time.monotonic() - stuck >= STALL_S:
                self.refused = errno.ETIMEDOUT
                self.owner.stalled.add(self.file)
        return len(view)


def _quiet(stream) -> Optional[Quiet]:
    under = getattr(stream, "buffer", None)
    under = getattr(under, "raw", under)
    return under if isinstance(under, Quiet) else None


def _rebuilt(stream, owner):
    try:
        raw = getattr(stream.buffer, "raw", stream.buffer)
        if isinstance(raw, Quiet) or not isinstance(raw, io.FileIO):
            return stream  # ours already, or a caller's own object
        quiet = Quiet(stream.fileno(), owner)
    except (AttributeError, OSError, ValueError):
        return stream
    try:
        stream.flush()
    except (OSError, ValueError) as error:
        quiet.refused, quiet.kept = getattr(error, "errno", None) or errno.EIO, True
    return io.TextIOWrapper(
        quiet if raw is stream.buffer else io.BufferedWriter(quiet),  # `python -u` has no buffer
        encoding=stream.encoding,
        errors=stream.errors,
        line_buffering=stream.line_buffering,
        write_through=stream.write_through,
    )


def install(owner: Any = _NOBODY) -> tuple:
    """Both streams rebuilt; the two they replace, for `restore`."""
    before = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = _rebuilt(sys.stdout, owner), _rebuilt(sys.stderr, owner)
    return before


def restore(before) -> None:
    """The replaced streams back, their buffers empty so the exit flush writes nothing; one that refused its flush stays out."""
    for name, stream in zip(("stdout", "stderr"), before or ()):
        ours = getattr(sys, name)
        quiet = _quiet(ours)
        if quiet is not None and ours is not stream:
            ours.flush()
            if not quiet.kept:
                setattr(sys, name, stream)
                quiet.release()


def lost() -> Optional[str]:
    quiet = _quiet(sys.stdout)
    if quiet is None:
        return None
    sys.stdout.flush()
    if quiet.refused in (None, errno.EPIPE) or quiet.tty:
        return None
    return os.strerror(quiet.refused)
