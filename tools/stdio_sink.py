"""UX-1931: stdout and stderr over a raw layer that turns quiet for good once its reader or its disk is gone.

`install` rebuilds both; the buffered and text layers, `fileno()`, `isatty()` and the interpreter's exit flush work as
before, but no write raises: EIO, EPIPE, ENOSPC and any other refusal make the stream quiet, EAGAIN and EINTR wait.
Once a signal came, a reader that stopped reading is waited for: `STALL_S` while the build is being stopped, whose file
is then muted until that stop is over, else `REPORT_S`, muted for good. A counted signal ends such a wait at once, but
the first of all, with no build left for it to stop, leaves the reader `STALL_S` more, and every later write.
UX-2751: a write an interrupt left is remembered: its buffer may drop what it held, or send a part twice.
`lost()` names what cut stdout short, never a reader that left (EPIPE, a hung-up terminal)."""

import errno
import io
import os
import select
import stat
import sys
import termios
import time
import types
from typing import Any, Optional

STALL_S = 2.0
REPORT_S = 60.0
_PTMX = os.makedev(5, 2)  # a pty's master: opened again, it is another pty
_CHUNK = select.PIPE_BUF  # a pipe with room takes this much without blocking
FOR_GOOD = -1  # no count of stops
_NOBODY = types.SimpleNamespace(
    stopping=False,
    building=False,
    first=None,
    presses=0,
    stops=0,
    hurried=False,
    stalled={},
    owed=(),
    ending=lambda: False,
)


def is_terminal(fd: int) -> bool:
    """Whether `fd` is a terminal, one already hung up included: `isatty` says no then."""
    try:
        termios.tcgetattr(fd)
    except termios.error as error:
        return error.args[0] == errno.EIO
    except (OSError, ValueError):
        return False
    return True


def own_description(fd: int) -> int:
    """A terminal takes a blocking write whole, however little room it has, and a second writer takes the room a poll found
    in a pipe: ours is its own, non-blocking description, so no other process sees the flag. `fd` itself when it is
    neither or cannot be opened again."""
    if not (is_terminal(fd) or stat.S_ISFIFO(os.fstat(fd).st_mode)) or os.fstat(fd).st_rdev == _PTMX:
        return fd
    try:
        own = os.open(f"/proc/self/fd/{fd}", os.O_WRONLY | os.O_NONBLOCK | os.O_NOCTTY)
    except OSError:
        return fd
    if os.fstat(own).st_rdev == os.fstat(fd).st_rdev:
        return own
    os.close(own)
    return fd


INTERRUPTED = "an interrupt came in a write"  # some of it may be missing, or there twice


class Quiet(io.FileIO):
    def __init__(self, fd: int, owner: Any = _NOBODY):
        super().__init__(fd, "wb", closefd=False)
        self.owner, self.refused, self.tty = owner, None, super().isatty()
        self.terminal, self.cut = is_terminal(fd), False  # `cut`: bytes a stalled reader never got
        self.out = own_description(fd)
        info = os.fstat(fd)
        self.file = info.st_dev, info.st_ino
        self.given_up = False
        self.interrupted = False  # an interrupt left a write
        self.kept = False  # the stream replaced holds bytes its descriptor refused

    def isatty(self) -> bool:
        return self.tty and self.refused is None

    def release(self) -> None:
        out, self.out = self.out, self.fileno()
        if out != self.out:
            os.close(out)

    def _muted(self) -> bool:
        return self.given_up or self.owner.stalled.get(self.file) in (FOR_GOOD, self.owner.stops)

    def write(self, data) -> int:
        try:
            view = memoryview(data).cast("B")
            if self.refused is None and self._muted():
                self.cut = True
            elif self.refused is None:
                self._write(view)
            return len(view)
        except (KeyboardInterrupt, SystemExit):
            self.interrupted = True
            raise

    def _write(self, view) -> None:
        owner = self.owner
        done, before, unsignalled, stuck, asked = 0, owner.presses, owner.first is None, None, None
        poll = select.poll()  # one per write: two threads may not share a poll
        poll.register(self.out, select.POLLOUT)
        try:
            while done < len(view):
                try:
                    if poll.poll(250):
                        done, stuck = done + os.write(self.out, view[done : done + _CHUNK]), None
                        continue
                except BlockingIOError:
                    time.sleep(0.05)  # room for less than this write needs
                except OSError as error:
                    self.refused = error.errno or errno.EIO
                    return
                stuck = stuck or time.monotonic()
                limit = REPORT_S if self.file in owner.owed else STALL_S
                brief = owner.stopping or owner.hurried or owner.ending()
                limit = STALL_S if brief else limit if owner.first is not None else float("inf")
                if unsignalled and owner.presses == before + 1 and not (owner.stopping or owner.building):
                    asked = asked or time.monotonic()
                    if time.monotonic() - max(stuck, asked) >= STALL_S:
                        self._stalled(FOR_GOOD, True)
                        return
                elif owner.presses != before or time.monotonic() - stuck >= limit:
                    # a stop, and the signal that brings one, leave the report owed to a reader that comes back
                    stop = owner.stopping or (unsignalled and owner.building)
                    self._stalled(owner.stops if stop else FOR_GOOD)
                    return
        except KeyboardInterrupt:  # UX-3330: between two polls too
            if done < len(view) and not poll.poll(0):
                self._stalled(FOR_GOOD, unsignalled)
            raise

    def _stalled(self, until: int, alone: bool = False) -> None:
        """Mute the file, or this stream `alone`: the other one may still say what was lost."""
        self.cut = True
        if alone:
            self.given_up = True
        else:
            self.owner.stalled[self.file] = until


def _quiet(stream) -> Optional[Quiet]:
    under = getattr(getattr(stream, "beneath", stream), "buffer", None)
    under = getattr(under, "raw", under)
    return under if isinstance(under, Quiet) else None


def _rebuilt(stream, owner):
    if hasattr(stream, "around"):  # a watch on what is printed (`bga/refusal.py`) stays above
        under = _rebuilt(stream.beneath, owner)
        return stream if under is stream.beneath else stream.around(under)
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
    quiet = _quiet(sys.stdout)
    owner.owed = (quiet.file,) if quiet is not None else ()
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
    if quiet.terminal or quiet.refused == errno.EPIPE:
        return None
    if quiet.refused is None:
        if quiet.cut:
            return "its reader stopped reading"
        return INTERRUPTED if quiet.interrupted else None
    return os.strerror(quiet.refused)
