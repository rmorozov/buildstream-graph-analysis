"""UX-1933: a relay whose ledger is on a full disk says so in one line, and takes no token it cannot book.

A small tmpfs filled to its last byte is the full disk. The relay, the gate's attach relay and dtlto each run
one job at a time beside three idle tokens; each names the ledger and errno 28 once, however many ticks refuse.
"""

import json
import os
import pty
import select
import socket
import subprocess
import tempfile
import threading
import time
import tty

import pytest

from tests import jobserver_peak, token_fault
from tests.unit.test_a_make_that_mints_its_own_pool_is_fed_from_ours import gate, helper, makes  # noqa: F401
from tools.native_trace import prebuilt

pytestmark = pytest.mark.timeout(120)
LINE = "the ledger {} refuses rows (errno 28: No space left on device)"


FULL = 'mount -t tmpfs -o size=8k none "$1" && head -c 8192 /dev/zero > "$1/l.jsonl" && shift && exec "$@"'


@pytest.fixture
def full(tmp_path):
    """`(ledger, argv prefix)`: the prefix runs a command where the ledger is on a full tmpfs of its own namespace."""
    disk = tmp_path / "disk"
    disk.mkdir()
    prefix = ["unshare", "-rm", "sh", "-c", FULL, "sh", str(disk)]
    if subprocess.run([*prefix, "true"], capture_output=True).returncode != 0:
        pytest.skip("this host refuses an unprivileged user namespace (unshare -Urm)")
    return disk / "l.jsonl", prefix


@pytest.fixture
def pool(tmp_path):
    os.mkfifo(tmp_path / "pool")
    fd = os.open(tmp_path / "pool", os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, b"abc")
    yield tmp_path / "pool", fd
    os.close(fd)


@pytest.mark.parametrize("arm", ["relay", "attach"])
def test_a_make_says_once_why_it_runs_one_job(tmp_path, full, pool, makes, helper, gate, arm):  # noqa: F811
    (path, fd), (ledger, prefix) = pool, full
    names = " ".join(f"t{i}" for i in range(6))
    job = '@echo "$$(date +%s.%N) +1" >> $(LOG); sleep 0.2; echo "$$(date +%s.%N) -1" >> $(LOG)'
    (tmp_path / "Makefile").write_text(f"all: {names}\n{names}:\n\t{job}\n")
    env = jobserver_peak.clean_env([jobserver_peak.WRAPPERS, makes("4.4.1")])
    env.update(BGA_TOKEN=helper, BST_TRACE_JOBSERVER_LEDGER=str(ledger), MAKEFLAGS=f" --jobserver-auth=fifo:{path}")
    if arm == "attach":
        env["LD_PRELOAD"] = gate
    argv = [*prefix, "make", "-j8", f"LOG={tmp_path}/log"]
    proc = subprocess.run(argv, cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0 and "refuses" not in proc.stdout, proc
    assert jobserver_peak.peak(tmp_path / "log") == (1, [1] * 6, 0)
    said = [line for line in proc.stderr.splitlines() if "refuses rows" in line]
    assert len(said) == 1 and LINE.format(ledger) in said[0], proc.stderr
    assert said[0].endswith("no token is taken: 1 at once until it accepts one"), proc.stderr
    assert sorted(os.read(fd, 9)) == sorted(b"abc")


def test_a_dtlto_link_says_once_why_it_keeps_to_its_slots(tmp_path, full, pool, helper):  # noqa: F811
    (path, fd), (ledger, prefix) = pool, full
    jobs = {"common": {"args": ["/bin/sh", "-c", "sleep 0.2"]}, "jobs": [{"args": [str(n)]} for n in range(4)]}
    (tmp_path / "jobs.json").write_text(json.dumps(jobs))
    env = jobserver_peak.clean_env([])
    env.update(BST_TRACE_JOBSERVER_LEDGER=str(ledger), MAKEFLAGS=f" --jobserver-auth=fifo:{path}")
    argv = [*prefix, helper, "dtlto", "--slots=1", str(tmp_path / "jobs.json")]
    proc = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc
    assert proc.stderr.count("refuses rows") == 1 and LINE.format(ledger) in proc.stderr, proc.stderr
    assert sorted(os.read(fd, 9)) == sorted(b"abc")


@pytest.mark.parametrize("verb", ["relay", "dtlto"])
@pytest.mark.parametrize("stderr", ["full", "vault"])
def test_a_stderr_with_no_room_or_that_is_the_vault_is_left_alone(tmp_path, pool, helper, verb, stderr):  # noqa: F811
    """A diagnostic never decides whether the build runs, and never mints tokens. The missing directory refuses each row."""
    path, fd = pool
    (tmp_path / "jobs.json").write_text(
        '{"common": {"args": ["/bin/sleep"]}, "jobs": [{"args": ["0.1"]}, {"args": ["0.1"]}]}'
    )
    words = {
        "relay": ["relay", "4", "--", "/bin/sleep", "0.3"],
        "dtlto": ["dtlto", "--slots=1", str(tmp_path / "jobs.json")],
    }
    env = jobserver_peak.clean_env([])
    env.update(BST_TRACE_JOBSERVER_LEDGER=str(tmp_path / "gone/l"), MAKEFLAGS=f" --jobserver-auth=fifo:{path}")
    r, w = os.pipe()
    if stderr == "full":
        os.set_blocking(w, False)
        while True:
            try:
                os.write(w, b"x" * 4096)
            except BlockingIOError:
                break
        os.set_blocking(w, True)
    proc = subprocess.Popen([helper, *words[verb]], env=env, stderr=w if stderr == "full" else fd)
    try:
        assert proc.wait(timeout=20) == 0
    finally:
        proc.kill()
        os.close(r)
        os.close(w)
    assert sorted(os.read(fd, 999)) == sorted(b"abc")


def test_a_ledger_that_takes_rows_is_not_named(tmp_path, pool, helper):  # noqa: F811
    path, _ = pool
    env = jobserver_peak.clean_env([])
    env.update(BST_TRACE_JOBSERVER_LEDGER=str(tmp_path / "l"), MAKEFLAGS=f" --jobserver-auth=fifo:{path}")
    argv = [helper, "relay", "4", "--", "/bin/sh", "-c", "sleep 0.2"]
    proc = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=30)
    assert (proc.returncode, proc.stderr) == (0, "") and (tmp_path / "l").stat().st_size > 0, proc


#: Another writer of the pipe: it takes the last room as the relay puts its line together, after any look at the pipe.
LAST_ROOM = r"""
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
int __real_vsnprintf(char *, size_t, const char *, va_list);
int __wrap_vsnprintf(char *to, size_t n, const char *fmt, va_list ap)
{
    if (strstr(fmt, "refuses rows")) {
        int fd = open("/proc/self/fd/2", O_WRONLY | O_NONBLOCK);
        while (write(fd, "x", 1) == 1)
            ;
        close(fd);
    }
    return __real_vsnprintf(to, n, fmt, ap);
}
int __wrap_snprintf(char *to, size_t n, const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    int got = __wrap_vsnprintf(to, n, fmt, ap);
    va_end(ap);
    return got;
}
"""


@pytest.mark.parametrize("kernel", [[], ["-DWRITE_NOWAIT=0x40000000"]], ids=["6.5", "older"])
def test_a_pipe_another_writer_fills_first_holds_no_relay(tmp_path, pool, kernel):
    path, fd = pool
    (tmp_path / "room.c").write_text(LAST_ROOM)
    flags = ["-U_FORTIFY_SOURCE", "-Wl,--wrap=vsnprintf", "-Wl,--wrap=snprintf", "-o", str(tmp_path / "relay")]
    subprocess.run(
        [*prebuilt.compiler()[0], str(token_fault.TOKEN_C), str(tmp_path / "room.c"), *flags, *kernel], check=True
    )
    env = jobserver_peak.clean_env([])
    env.update(BST_TRACE_JOBSERVER_LEDGER=str(tmp_path / "gone/l"), MAKEFLAGS=f" --jobserver-auth=fifo:{path}")
    argv = [str(tmp_path / "relay"), "relay", "4", "--", "/bin/sleep", "0.3"]
    r, w = os.pipe()
    proc = subprocess.Popen(argv, env=env, stderr=w)
    try:
        assert proc.wait(timeout=20) == 0
        assert os.read(r, 1 << 20).strip(b"x") == b"" and os.get_blocking(w), "filled, and fd 2's own flags left alone"
    finally:
        proc.kill()
        os.close(r)
        os.close(w)
    assert sorted(os.read(fd, 999)) == sorted(b"abc")


def said_until(fd, last):
    """What `fd` gives up to `last`, or in 10 s: a terminal hands over what was written a moment after the write (UX-4446)."""
    said, end = b"", time.monotonic() + 10
    while last not in said and time.monotonic() < end:
        if select.select([fd], [], [], 0.1)[0]:
            said += os.read(fd, 9999)
    return said


def test_a_line_that_comes_after_the_first_read_is_read():
    r, w = os.pipe()
    os.write(w, b"first\n")
    late = threading.Timer(0.3, os.write, (w, b"after\n"))
    late.start()
    try:
        assert said_until(r, b"after\n") == b"first\nafter\n"
    finally:
        late.join()
        os.close(r)
        os.close(w)


@pytest.mark.parametrize("kind", ["pipe", "socket", "file", "terminal", "a terminal's master"])
def test_the_line_reaches_each_kind_of_stderr(tmp_path, pool, helper, kind):  # noqa: F811
    path, _ = pool
    env = jobserver_peak.clean_env([])
    env.update(BST_TRACE_JOBSERVER_LEDGER=str(tmp_path / "gone/l"), MAKEFLAGS=f" --jobserver-auth=fifo:{path}")
    if kind == "file":
        w = os.open(tmp_path / "err", os.O_RDWR | os.O_CREAT)
        r = os.open(tmp_path / "err", os.O_RDONLY)
    elif kind == "socket":
        r, w = (end.detach() for end in socket.socketpair())
    else:
        r, w = os.pipe() if kind == "pipe" else pty.openpty()
        r, w = (w, r) if "master" in kind else (r, w)
        "master" in kind and tty.setraw(r)
    try:
        argv = [helper, "relay", "4", "--", "/bin/sh", "-c", "sleep 0.2; echo after >&2"]
        assert subprocess.run(argv, env=env, stderr=w, timeout=20).returncode == 0
        said = said_until(r, b"after").decode().splitlines()
        assert len(said) == 2 and "refuses rows (errno 2" in said[0] and said[1] == "after", said
        assert os.get_blocking(w)
    finally:
        os.close(r)
        os.close(w)


@pytest.mark.parametrize("cell", ["another uid's pipe", "another uid's terminal", "read-only"])
def test_the_line_goes_where_fd_2_goes_and_nowhere_else(helper, cell):  # noqa: F811
    """A second open of fd 2 is refused another uid's pipe, and may write where fd 2 may not."""
    other = cell != "read-only"
    if other and (os.geteuid() != 0 or tuple(map(int, os.uname().release.split(".")[:2])) < (6, 5)):
        pytest.skip("needs root, and a pipe that takes RWF_NOWAIT (Linux 6.5)")
    with tempfile.TemporaryDirectory() as shared:  # pytest's own directories are closed to that uid
        os.chmod(shared, 0o755)
        os.mkfifo(path := f"{shared}/pool")
        os.chmod(path, 0o666)
        r, w = pty.openpty() if "terminal" in cell else os.pipe()
        vault = os.open(path, os.O_RDWR | os.O_NONBLOCK)
        os.write(vault, b"abc")
        env = jobserver_peak.clean_env([])
        env.update(BST_TRACE_JOBSERVER_LEDGER="/nowhere/l", MAKEFLAGS=f" -j4 --jobserver-auth=fifo:{path}")
        who = {"user": 65534, "group": 65534, "extra_groups": []} if other else {}
        argv = [helper, "relay", "4", "--", "/bin/sleep", "0.3"]
        try:
            ran = subprocess.run(argv, env=env, stderr=w if other else r, timeout=20, **who)
            os.write(w, b"#end")
            assert ran.returncode == 0 and said_until(r, b"#end").count(b"refuses rows") == other
            assert sorted(os.read(vault, 99)) == sorted(b"abc")
        finally:
            for fd in (r, w, vault):
                os.close(fd)
