"""UX-3668: a line of `bga-token` holds a build for 1 s at most over the life of its process, whatever stderr is full of.

The client is linked with a `nanosleep` of the test's: it counts the naps `say()` takes in tens of ms, and at the fifth it can
drain stderr or send TERM, so no cell waits on the host's speed. 1 s of naps is at most 100 of them.
"""

import functools
import json
import os
import pty
import re
import signal
import socket
import subprocess
import time

import pytest

from tests import jobserver_peak, token_fault
from tools.jobserver.ledger import read_jobserver_ledger
from tools.native_trace import prebuilt

pytestmark = pytest.mark.timeout(120)
NAPS = r"""
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>
int __real_nanosleep(const struct timespec *, struct timespec *);
int __real_open(const char *, int, ...);
int __wrap_nanosleep(const struct timespec *t, struct timespec *rest)
{
    static int naps;
    char all[4096];
    const char *drain = getenv("NAP_DRAIN"), *sig = getenv("NAP_SIGNAL");
    int log = __real_open(getenv("NAP_LOG"), O_WRONLY | O_APPEND | O_CREAT, 0600);
    for (long ms = t->tv_sec * 1000 + t->tv_nsec / 1000000; ms > 0; ms -= 10)
        if (write(log, ".", 1) != 1)
            abort();
    close(log);
    if (++naps == 5 && drain)
        while (read(atoi(drain), all, sizeof all) > 0)
            ;
    if (naps == 5 && sig)
        kill(getpid(), atoi(sig));
    if (getenv("NAP_LONG"))
        usleep(1000000);
    return __real_nanosleep(t, rest);
}
ssize_t __real_send(int, const void *, size_t, int);
ssize_t __wrap_send(int fd, const void *line, size_t n, int flags)
{
    size_t part = getenv("PART") ? (size_t)atoi(getenv("PART")) : n;
    return __real_send(fd, line, part < n ? part : n, flags);
}
int __real_poll(struct pollfd *, nfds_t, int);
int __wrap_poll(struct pollfd *p, nfds_t n, int ms)
{
    int k = __real_poll(p, n, ms), fd = -1;
    if (getenv("FILL_LATE") && n == 1 && p->fd == 2 && (fd = __real_open("/proc/self/fd/2", O_WRONLY | O_NONBLOCK | O_NOCTTY)) >= 0)
        for (int quiet = 0; quiet < 3; usleep(10000))
            while (write(fd, "x", 1) == 1 || !++quiet)
                ;
    if (fd >= 0)
        close(fd);
    return k;
}
int __wrap_open(const char *path, int flags, ...)
{
    va_list ap;
    va_start(ap, flags);
    int mode = va_arg(ap, int);
    va_end(ap);
    if (getenv("NO_PROC") && !strncmp(path, "/proc/self/fd/2", 16)) {
        errno = ENOENT;
        return -1;
    }
    return __real_open(path, flags, mode);
}
"""
OLDER = "-DWRITE_NOWAIT=0x40000000"  # a flag no kernel knows: as one before 6.5 answers for a pipe
KINDS = {
    "pipe": ("pipe", "now", {}),
    "older pipe": ("pipe", "older", {}),
    "older pipe, no /proc": ("pipe", "older", {"NO_PROC": "1"}),
    "socket": ("socket", "now", {}),
    "terminal": ("terminal", "now", {}),
    "terminal of another user": ("terminal", "now", {"NO_PROC": "1"}),
}


@pytest.fixture(scope="module")
def clients(tmp_path_factory):
    where = tmp_path_factory.mktemp("client")
    (where / "naps.c").write_text(NAPS)
    built = {}
    for name, flags in (("now", []), ("older", [OLDER])):
        built[name] = str(where / name)
        argv = [*prebuilt.compiler()[0], str(token_fault.TOKEN_C), str(where / "naps.c"), "-U_FORTIFY_SOURCE", *flags]
        subprocess.run(
            [
                *argv,
                "-Wl,--wrap=nanosleep",
                "-Wl,--wrap=open",
                "-Wl,--wrap=send",
                "-Wl,--wrap=poll",
                "-o",
                built[name],
            ],
            check=True,
        )
    return built


@pytest.fixture
def pool(tmp_path):
    os.mkfifo(tmp_path / "vault")
    fd = os.open(tmp_path / "vault", os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, b"abc")
    yield fd
    os.close(fd)


def _full(kind):
    """`(read end, write end)` of a `kind` that takes not one byte more; fd 2's own flags stay as they were."""
    if kind == "socket":
        r, w = (end.detach() for end in socket.socketpair())
    else:
        r, w = os.pipe() if kind == "pipe" else pty.openpty()
    os.set_blocking(r, False)
    if kind == "empty terminal":
        return r, w
    os.set_blocking(w, False)
    for size in (4096, 1):
        quiet = 0
        while quiet < 3:  # a terminal takes more once its flush has moved what it had
            try:
                os.write(w, b"x" * size)
                quiet = 0
            except BlockingIOError:
                quiet += 1
                time.sleep(0.01 if kind == "terminal" else 0)
    os.set_blocking(w, True)
    return r, w


def _cells(tmp_path):
    """`{who says it: (argv after the client, its exit, the ledger refused mid-run, MAKEFLAGS' auth)}`."""
    vault, book = tmp_path / "vault", tmp_path / "book"
    # One rename: Ubuntu 26.04's `ln -sfn` unlinks first, so one of four at once fails, and its line would wait for the full stderr.
    fill = f"exec 2>/dev/null; sleep 0.3; ln -s /dev/full {book}.$$ && mv -T {book}.$$ {book}"
    (tmp_path / "jobs.json").write_text(
        json.dumps({"common": {"args": ["/bin/sh", "-c", fill]}, "jobs": [{"args": [str(n)]} for n in range(4)]})
    )
    (tmp_path / "bad.json").write_text("{")
    here, gone = f"fifo:{vault}", f"fifo:{tmp_path / 'gone'}"
    run = ["run", "--tool", "ld.lld", "--cap", "3", "--budget-ms", "500", "--"]
    return {
        "run, a release refused": ([*run, "/bin/sh", "-c", fill], 0, here),
        "run, no pool": ([*run, "/bin/true"], 0, gone),
        "run, no such tool": ([*run, "/no/such"], 127, here),
        "run, neither": ([*run, "/no/such"], 127, gone),
        "relay, releases refused": (["relay", "4", "--", "/bin/sh", "-c", RELAYED.format(fill=fill)], 0, here),
        "relay, no pool": (["relay", "4", "--", "/bin/true"], 0, gone),
        "relay, no such tool": (["relay", "4", "--", "/no/such"], 127, here),
        "as, no such tool": (["as", "make", "--", "/no/such"], 127, here),
        "dtlto, releases refused": (["dtlto", "--slots=1", str(tmp_path / "jobs.json")], 0, here),
        "dtlto, no pool": (["dtlto", "--slots=1", str(tmp_path / "jobs.json")], 0, gone),
        "dtlto, a list cut short": (["dtlto", "--slots=1", str(tmp_path / "bad.json")], 2, here),
    }


#: A stand-in for make: it takes the relay's whole pool, fills the disk, and puts the pool back.
RELAYED = (
    "a=${{MAKEFLAGS##*--jobserver-auth=}}; exec 8<&${{a%,*}} 9>&${{a#*,}}; "
    't=$(dd bs=1 count=3 <&8 2>/dev/null); {fill}; printf %s "$t" >&9'
)
SAYS = [
    "run, a release refused",
    "run, no pool",
    "run, no such tool",
    "relay, releases refused",
    "relay, no pool",
    "relay, no such tool",
    "as, no such tool",
    "dtlto, releases refused",
    "dtlto, no pool",
    "dtlto, a list cut short",
]


def _go(tmp_path, pool, client, kind, cell, **extra):
    """`(exit, naps, vault bytes and tokens owed, the read end's text)` of one client over a full stderr."""
    words, _, auth = _cells(tmp_path)[cell]
    book, ledger = tmp_path / "book", tmp_path / "book.jsonl"
    ledger.touch()
    book.symlink_to(ledger)
    env = jobserver_peak.clean_env([])
    env.update(BST_TRACE_JOBSERVER_LEDGER=str(book), BST_TRACE_JOBSERVER_AUDITED="1", NAP_LOG=str(tmp_path / "naps"))
    env.update(MAKEFLAGS=f" -j4 --jobserver-auth={auth}")
    r, w = _full(kind)
    if extra.pop("drain", None):
        extra["NAP_DRAIN"] = str(r)
    timer = extra.pop("timer", 0)
    env.update(extra)
    try:
        quiet = {"stdout": subprocess.DEVNULL, "pass_fds": [r], "start_new_session": True}
        if timer:
            quiet["preexec_fn"] = functools.partial(signal.setitimer, signal.ITIMER_REAL, timer)
        proc = subprocess.Popen([client, *words], env=env, stderr=w, **quiet)
        code = proc.wait(timeout=30)
        assert os.get_blocking(w), "fd 2's flags are every other writer's"
        try:
            left = os.read(r, 1 << 22)
        except BlockingIOError:
            left = b""
    finally:
        if proc.poll() is None:  # a held client's child is held with it
            os.killpg(proc.pid, signal.SIGKILL)
        os.close(r)
        os.close(w)
    naps = len((tmp_path / "naps").read_text()) if (tmp_path / "naps").exists() else 0
    rows = read_jobserver_ledger(str(ledger))
    owed = sum({"acquire": 1, "release": -1}.get(row["event"], 0) * row.get("tokens", 0) for row in rows)
    return code, naps, jobserver_peak.left(pool) + owed, left


@pytest.mark.parametrize("cell", SAYS)
def test_no_line_holds_the_client_past_its_second(tmp_path, pool, clients, cell):
    code, naps, tokens, _ = _go(tmp_path, pool, clients["now"], "pipe", cell)
    assert (code, tokens) == (_cells(tmp_path)[cell][1], 3)
    assert 0 < naps <= 100, naps


def test_every_line_of_the_client_goes_through_say():
    """So the ten cells above stand for each: no other call of the client writes to stderr."""
    text = re.sub(r"/\*[\s\S]*?\*/", "", token_fault.TOKEN_C.read_text())
    assert not re.findall(r"\bstderr\b|\bperror\(|\bdprintf\(|\bv?warnx?\(|\berrx?\(|STDERR_FILENO", text)
    body = text[text.index("static ssize_t write_child(") : text.index("static void put(")]
    assert re.findall(r"\b\w*(?:write|send|splice)\w*\(2,", text) == re.findall(
        r"\b\w*(?:write|send|splice)\w*\(2,", body
    )


@pytest.mark.parametrize("timer", [0, 0.3])
def test_a_terminal_filled_after_it_said_it_had_room_holds_no_client(tmp_path, pool, clients, timer):
    """Another user's, so it cannot be opened again. A timer the caller left running ends the tool, as it would without us."""
    code, naps, tokens, _ = _go(
        tmp_path, pool, clients["now"], "empty terminal", "run, no pool", timer=timer, NO_PROC="1", FILL_LATE="1"
    )
    assert (code, tokens) == (-signal.SIGALRM if timer else 0, 3) and 0 < naps <= 110, naps


def test_a_terminal_with_room_that_costs_a_nap_a_line_costs_a_second_in_all(tmp_path, pool, clients):
    """One nap of a second is the whole of it: the second line, for the command that is not there, is dropped."""
    code, naps, tokens, said = _go(
        tmp_path, pool, clients["now"], "empty terminal", "run, neither", NO_PROC="1", NAP_LONG="1"
    )
    assert (code, naps, tokens) == (127, 1, 3), said
    assert b"jobserver unavailable" in said and b"cannot run" not in said, said


def test_a_line_taken_in_parts_is_whole(tmp_path, pool, clients):
    code, naps, tokens, said = _go(
        tmp_path, pool, clients["now"], "socket", "run, a release refused", drain=True, PART="7"
    )
    assert (code, tokens) == (0, 3) and 5 <= naps <= 100, naps
    assert b"3 token(s) left to the leak audit" in said, said


@pytest.mark.parametrize("kind", KINDS)
def test_nor_does_any_kind_of_stderr(tmp_path, pool, clients, kind):
    what, build, extra = KINDS[kind]
    code, naps, tokens, _ = _go(tmp_path, pool, clients[build], what, "relay, releases refused", **extra)
    assert (code, tokens) == (0, 3) and 0 < naps <= 100, naps


@pytest.mark.parametrize("kind", KINDS)
def test_a_reader_that_comes_within_the_second_gets_the_line(tmp_path, pool, clients, kind):
    what, build, extra = KINDS[kind]
    code, naps, tokens, said = _go(tmp_path, pool, clients[build], what, "run, a release refused", drain=True, **extra)
    assert (code, tokens) == (0, 3) and 5 <= naps <= 100, naps
    assert b"3 token(s) left to the leak audit" in said, said


def test_a_term_within_the_second_is_heard_after_it(tmp_path, pool, clients):
    code, naps, tokens, _ = _go(
        tmp_path, pool, clients["now"], "pipe", "run, a release refused", NAP_SIGNAL=str(int(signal.SIGTERM))
    )
    assert (code, tokens) == (-signal.SIGTERM, 3) and naps <= 100, naps


@pytest.mark.parametrize("cell", ["run, no such tool", "relay, no such tool", "as, no such tool"])
def test_a_reader_that_is_gone_changes_no_exit(tmp_path, pool, clients, cell):
    """Said with the caller's signals back in place: the line's own SIGPIPE was the exit, 141."""
    words, code, auth = _cells(tmp_path)[cell]
    env = jobserver_peak.clean_env([])
    env.update(MAKEFLAGS=f" -j4 --jobserver-auth={auth}", NAP_LOG=str(tmp_path / "naps"))
    r, w = os.pipe()
    os.close(r)
    ran = subprocess.run([clients["now"], *words], env=env, stderr=w, timeout=30, restore_signals=True)
    os.close(w)
    assert (ran.returncode, jobserver_peak.left(pool)) == (code, 3)
