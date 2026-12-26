"""UX-3774: the directories a command deletes at its end, listed from the instant each exists.

SIGTERM and SIGHUP end a process with no `finally` and no `atexit`. From the first `make` on, each of them that was at its
default action removes what is listed, then ends the process as that signal does. Another owner's handler stands."""

import atexit
import contextlib
import os
import shutil
import signal
import tempfile
import threading
import uuid
from typing import Optional

_ENDS = (signal.SIGTERM, signal.SIGHUP)
_ENDS_AND_INT = (*_ENDS, signal.SIGINT)
_making = threading.Lock()  # held by a thread that is not the main one: a handler runs on that one, and waits for it
_made: dict = {}  # each path, and the process that made it: a fork owns none of them


def guard() -> None:
    """Called by the main thread before any other makes a directory; `make` calls it too."""
    if threading.current_thread() is threading.main_thread():
        for sig in _ENDS:
            if signal.getsignal(sig) is signal.SIG_DFL:
                signal.signal(sig, _end)


def make(prefix: str, parent: Optional[str] = None) -> str:
    """A new directory, gone at exit, at `remove`, and at a signal that ends the process."""
    path = os.path.join(parent or tempfile.gettempdir(), prefix + uuid.uuid4().hex)
    guard()
    with contextlib.nullcontext() if threading.current_thread() is threading.main_thread() else _making:
        _made[path] = os.getpid()  # first: another thread's signal runs the handler between any two lines
        os.mkdir(path, 0o700)
    return path


def remove(path: str) -> None:
    shutil.rmtree(path, ignore_errors=True)
    _made.pop(path, None)


@contextlib.contextmanager
def directory(prefix: str, parent: Optional[str] = None):
    path = make(prefix, parent)
    try:
        yield path
    finally:
        remove(path)


@atexit.register
def _remove_all() -> None:
    # Ignored, not only blocked: a server's thread would take the next one, and this one raise for it.
    mask = signal.pthread_sigmask(signal.SIG_BLOCK, _ENDS_AND_INT)
    before = {sig: signal.signal(sig, signal.SIG_IGN) for sig in _ENDS_AND_INT if _made}
    for path in [path for path, pid in _made.items() if pid == os.getpid()]:
        remove(path)
    for sig, how in before.items():
        signal.signal(sig, how if how is not None else signal.SIG_DFL)
    signal.pthread_sigmask(signal.SIG_SETMASK, mask)


def _end(signum: int, _frame) -> None:
    signal.pthread_sigmask(signal.SIG_BLOCK, _ENDS_AND_INT)
    _making.acquire(timeout=1)
    _remove_all()
    signal.signal(signum, signal.SIG_DFL)
    os.kill(os.getpid(), signum)
    signal.pthread_sigmask(signal.SIG_UNBLOCK, [signum])
    os._exit(128 + signum)  # pid 1 is sent no signal that it leaves at its default
