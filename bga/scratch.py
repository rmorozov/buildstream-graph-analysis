"""UX-3774: the directories a command deletes at its end, listed from the instant each exists.

SIGTERM and SIGHUP end a process with no `finally` and no `atexit`. While anything is listed, each of them that was at its
default action removes it, then ends the process as that signal does. Another owner's handler stands, and a thread that
is not the main one cannot set one: the main thread makes a directory before it starts any that does."""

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


def _change(old, new) -> None:
    """`new` for each signal whose handler is `old`; only the main thread may."""
    if threading.current_thread() is threading.main_thread():
        mask = signal.pthread_sigmask(signal.SIG_BLOCK, _ENDS)  # one that came is handled here; Python drops it else
        for sig in _ENDS:
            if signal.getsignal(sig) == old:
                signal.signal(sig, new)
        signal.pthread_sigmask(signal.SIG_SETMASK, mask)


def make(prefix: str, parent: Optional[str] = None) -> str:
    """A new directory, gone at exit, at `remove`, and at a signal that ends the process."""
    path = os.path.join(parent or tempfile.gettempdir(), prefix + uuid.uuid4().hex)
    _change(signal.SIG_DFL, _end)
    with contextlib.nullcontext() if threading.current_thread() is threading.main_thread() else _making:
        _made[path] = os.getpid()  # first: another thread's signal runs the handler between any two lines
        os.mkdir(path, 0o700)
    return path


def remove(path: str) -> None:
    shutil.rmtree(path, ignore_errors=True)
    _made.pop(path, None)
    if not _made:
        _change(_end, signal.SIG_DFL)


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
    _making.acquire(timeout=1)  # and kept: another thread makes none from here on
    before = {sig: signal.signal(sig, signal.SIG_IGN) for sig in _ENDS_AND_INT if _made}
    for path in [path for path, pid in _made.items() if pid == os.getpid()]:
        remove(path)
    for sig, how in before.items():
        signal.signal(sig, how if how is not None else signal.SIG_DFL)
    signal.pthread_sigmask(signal.SIG_SETMASK, mask)


def _end(signum: int, _frame) -> None:
    signal.pthread_sigmask(signal.SIG_BLOCK, _ENDS_AND_INT)
    _remove_all()
    signal.signal(signum, signal.SIG_DFL)
    os.kill(os.getpid(), signum)
    signal.pthread_sigmask(signal.SIG_UNBLOCK, [signum])
    os._exit(128 + signum)  # pid 1 is sent no signal that it leaves at its default
