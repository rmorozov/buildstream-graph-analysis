"""UX-2220: bst's keeper, a child subreaper: one `D` on bga's pipe once bst's whole tree has left.

bga side: `spawn_argv(launch, fd)` is `([python, -I, this file, fd], env)`, bst's argv in env (`BGA_KEEPER_ARGV`,
chunked under MAX_ARG_STRLEN), so `pgrep -f bst` never matches the keeper. Keeper side (stdlib only): refuses
(exit 2) unless `/proc` is its own pid namespace's, sets PR_SET_CHILD_SUBREAPER, and starts the child in its own
session with pipe C's write end named in `BGA_KEEPER_CLEAN` (`fd:dev:ino`) and PR_SET_PDEATHSIG=SIGKILL, so a
SIGKILLed keeper takes it along. While the child is unreaped INT and TERM go to its group, USR1 SIGKILLs it, and any
other signal that would end the keeper reaches the group as TERM (UX-2234). At its reap: exited by code with `AC` on C
and no signal forwarded -> `D` at once, nothing ended. Else every other child gets TERM then CONT once, to its group
and its pid, `buildbox-casd` once no other is left, KILL to all from +15 s; at waitpid's ECHILD `K` (C read anything:
armed, the tree did not end clean) or `N` (C read nothing: never armed); exit without a byte at +45 s. Exits as its
child did.
"""

import contextlib
import ctypes
import json
import os
import resource
import signal
import subprocess
import sys
import time

ARGV_ENV = "BGA_KEEPER_ARGV"
CLEAN_ENV = "BGA_KEEPER_CLEAN"
CHUNK = 65536  # each env string stays under MAX_ARG_STRLEN (128 KiB)
PR_SET_CHILD_SUBREAPER = 36
PR_SET_PDEATHSIG = 1
CASD = "buildbox-casd"
TICK_S, KILL_S, GIVE_UP_S = 0.05, 15.0, 45.0
#: Not taken: what cannot be, what stops or does nothing by default, and PIPE and XFSZ, which CPython ignores (an
#: ignored signal is still queued once blocked, so `say` to a dead stderr would forward one).
_LEFT = {signal.SIGKILL, signal.SIGSTOP, signal.SIGTSTP, signal.SIGTTIN, signal.SIGTTOU, signal.SIGCONT}
_LEFT |= {signal.SIGURG, signal.SIGWINCH, signal.SIGPIPE, signal.SIGXFSZ}
SIGNALS = tuple(signal.valid_signals() - _LEFT)
AS_SENT = (signal.SIGINT, signal.SIGTERM)  # the two bst handles
WALL = 0x40000000  # __WALL: clone children too
LIBC = ctypes.CDLL(None, use_errno=True)


def spawn_argv(launch, fd):
    """`(argv, env additions)` that run `launch` under the keeper, `D` written to `fd`."""
    text = json.dumps([str(word) for word in launch])
    chunks = [text[at : at + CHUNK] for at in range(0, len(text), CHUNK)]
    env = {ARGV_ENV: str(len(chunks)), **{f"{ARGV_ENV}_{n}": chunk for n, chunk in enumerate(chunks)}}
    return [sys.executable, "-I", os.path.abspath(__file__), str(fd)], env


def say(text):
    with contextlib.suppress(OSError):  # bga gone: stderr is a pipe with no reader; unbuffered, so exit flushes none
        os.write(2, f"bga: keeper: {text}\n".encode("utf-8", "replace"))


def _child_argv(env):
    count = int(env.pop(ARGV_ENV))
    return json.loads("".join(env.pop(f"{ARGV_ENV}_{n}") for n in range(count)))


def _children(me):
    """`{(pid, start): comm}` of this process's live children (a `Z` with threads too), from each stat's ppid."""
    found = {}
    for name in os.listdir("/proc"):
        if not name.isdigit():
            continue
        try:
            with open(f"/proc/{name}/stat", "rb") as handle:
                stat = handle.read()
        except OSError:
            continue
        head, _, tail = stat.rpartition(b")")
        fields = tail.split()
        if len(fields) > 19 and int(fields[1]) == me and (fields[0] != b"Z" or _threads_left(name)):
            found[(int(name), int(fields[19]))] = head.partition(b"(")[2].decode("utf-8", "replace")
    return found


def _threads_left(name):
    """A `Z` leader whose `task/` lists more than itself: its main thread exited, its process did not."""
    try:
        return len(os.listdir(f"/proc/{name}/task")) > 1
    except OSError:
        return False


def _hit(pid, sig, own_group):
    """`sig` to `pid`'s group (never ours) and to `pid`; a target that refuses is skipped."""
    with contextlib.suppress(OSError):
        group = os.getpgid(pid)
        if group != own_group:
            os.killpg(group, sig)
    with contextlib.suppress(OSError):
        os.kill(pid, sig)


class Drain:
    """The abnormal path's rounds: TERM and CONT once each, casd last, KILL each round from `KILL_S`."""

    def __init__(self, now):
        self.started, self.termed, self.me, self.group = now, set(), os.getpid(), os.getpgrp()

    def round(self, now):
        kids = _children(self.me)
        others = {key for key, comm in kids.items() if comm != CASD}
        for key in (others or set(kids)) - self.termed:
            self.termed.add(key)
            _hit(key[0], signal.SIGTERM, self.group)
            _hit(key[0], signal.SIGCONT, self.group)
        if now - self.started >= KILL_S:
            for key in kids:
                _hit(key[0], signal.SIGKILL, self.group)


def _reap(child_pid):
    """`(the child's status or None, ECHILD)` after reaping every child that has exited."""
    status = None
    while True:
        try:
            pid, got = os.waitpid(-1, os.WNOHANG | WALL)
        except ChildProcessError:
            return status, True
        if pid == 0:
            return status, False
        if pid == child_pid:
            status = got


def _write_d(fd, byte=b"D"):
    with contextlib.suppress(OSError):  # EPIPE: bga is gone
        os.write(fd, byte)


def _exit_as(status):
    if os.WIFEXITED(status):
        return os.WEXITSTATUS(status)
    sig = os.WTERMSIG(status)
    with contextlib.suppress(OSError, ValueError):  # SIGKILL takes no handler
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        signal.signal(sig, signal.SIG_DFL)
    signal.pthread_sigmask(signal.SIG_UNBLOCK, [sig])
    os.kill(os.getpid(), sig)
    return 128 + sig


def _clean(fd):
    """Up to two bytes of C: `A` once bst_patch armed it, `C` after it once cli() ended idle and ended no job."""
    try:
        return os.read(fd, 2)
    except OSError:
        return b""


def _dies_with(keeper_pid):
    """The child's preexec: the mask emptied, SIGKILL on the keeper's death, a keeper already gone fatal."""

    def setup():
        signal.pthread_sigmask(signal.SIG_SETMASK, [])
        LIBC.prctl(PR_SET_PDEATHSIG, signal.SIGKILL, 0, 0, 0)
        if os.getppid() != keeper_pid:  # the keeper died between fork and the prctl
            os.kill(os.getpid(), signal.SIGKILL)

    return setup


def main(argv):
    try:
        own = os.readlink("/proc/self") == str(os.getpid())
    except OSError:
        own = False
    if not own:
        say("refused: /proc is not this pid namespace's")
        return 2
    try:
        d_fd, env = int(argv[0]), dict(os.environ)
        child_argv = _child_argv(env)
        os.set_inheritable(d_fd, False)
    except (IndexError, KeyError, ValueError, OSError) as error:
        say(f"refused: no D fd or no argv ({type(error).__name__}: {error})")
        return 2
    if LIBC.prctl(PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0) != 0:
        say(f"refused: PR_SET_CHILD_SUBREAPER: {os.strerror(ctypes.get_errno())}")
        return 2
    clean_r, clean_w = os.pipe()
    info = os.fstat(clean_w)
    env[CLEAN_ENV] = f"{clean_w}:{info.st_dev}:{info.st_ino}"
    signal.pthread_sigmask(signal.SIG_BLOCK, SIGNALS)
    if signal.getsignal(signal.SIGINT) is signal.default_int_handler:  # it would raise in the child before its exec
        signal.signal(signal.SIGINT, signal.SIG_DFL)
    try:
        child = subprocess.Popen(
            child_argv, env=env, pass_fds=(clean_w,), start_new_session=True, preexec_fn=_dies_with(os.getpid())
        )
    except Exception as error:  # Popen has reaped a child it raises for, so bst never ran
        _write_d(d_fd)  # first: `say` blocks on a full stderr no one reads
        say(f"bst did not start: {type(error).__name__}: {error}")
        return 127
    os.close(clean_w)
    os.set_blocking(clean_r, False)
    return _loop(child.pid, d_fd, clean_r)


def _loop(child_pid, d_fd, clean_r):
    status, drain, forwarded, read = None, None, False, b""
    while True:
        got = signal.sigtimedwait(SIGNALS, TICK_S)
        if got is not None and status is None and got.si_signo != signal.SIGCHLD:
            sig = got.si_signo if got.si_signo in AS_SENT else signal.SIGTERM
            sig = signal.SIGKILL if got.si_signo == signal.SIGUSR1 else sig
            with contextlib.suppress(OSError):
                os.killpg(child_pid, sig)
            forwarded = True
        reaped, alone = _reap(child_pid)
        now = time.monotonic()
        if reaped is not None:
            status = reaped
            read = _clean(clean_r)
            if read == b"AC" and os.WIFEXITED(status) and not forwarded:
                _write_d(d_fd)
                return _exit_as(status)
            drain = Drain(now)
        if drain is None:
            continue
        if alone:
            _write_d(d_fd, b"K" if read else b"N")
            return _exit_as(status)
        if now - drain.started >= GIVE_UP_S:
            say(f"gave up after {GIVE_UP_S:g} s: bst's tree is still running; no D")
            return _exit_as(status)
        try:
            drain.round(now)
        except Exception as error:  # a round's error is one line; the drain goes on
            say(f"drain round: {type(error).__name__}: {error}")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
