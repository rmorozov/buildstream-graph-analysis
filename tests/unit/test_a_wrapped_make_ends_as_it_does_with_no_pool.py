"""UX-2758: a make on the injected pool ends as the same make with no pool, and a signal's end gives its tokens back.

Real makes (4.2.1, 4.3, 4.4.1; pins staged on first use) behind the `make` wrapper with this tree's jsgate loaded, a FIFO
or pipe of three tokens, `ulimit -f 1` and a stderr already past it. Each status is read beside the same make with neither
pool nor wrapper.
"""

import array
import fcntl
import os
import pathlib
import signal
import subprocess
import termios
import time

import pytest
import token_fault

from tests import jobserver_peak
from tools import compat_clients, nix_store_fetch
from tools.native_trace import prebuilt

pytestmark = pytest.mark.timeout(120)
SEED = b"abc"
VERSIONS = {
    "4.2.1": lambda: nix_store_fetch.PINS["x86_64"]["paths"]["make-4.2"]["store_path"],
    "4.3": lambda: jobserver_peak.MAKE_43,
    "4.4.1": lambda: compat_clients.PINS["make"][0],
}
MAKEFILE = """\
P = $(shell printf %0200d 0)
loud: c1 c2 c3 c4 c5 c6 c7 c8
c%:
\tsleep 0.3 # $(P)
quiet: q1 q2
q%:
\t@:
long: l1 l2 l3 l4
l%:
\t@echo >> up; sleep 1
deaf: d1 d2 d3 d4
d%:
\t@trap '' TERM INT; echo >> up; sleep 1
nested:
\t+@$(MAKE) -j3 quiet
"""


@pytest.fixture(scope="module")
def tools_built(tmp_path_factory):
    cc, reason = prebuilt.compiler()
    assert cc, reason
    gate = tmp_path_factory.mktemp("jsgate") / "jsgate.so"
    subprocess.run(prebuilt.jsgate_argv(cc, str(gate)), check=True, capture_output=True)
    helper = token_fault.build_helper()
    assert helper, "this tree's token.c did not build"
    return helper, str(gate)


@pytest.fixture(scope="module", params=sorted(VERSIONS))
def make_dir(request, tmp_path_factory):
    shim = pathlib.Path(jobserver_peak.pinned_make(VERSIONS[request.param]())).read_text()
    out = tmp_path_factory.mktemp(f"make-{request.param}")
    (out / "make").write_text(shim.replace('--argv0 "$0"', "--argv0 make"))
    (out / "make").chmod(0o755)
    return out


class _Cell:
    """One directory with the makefile, a stderr file of 4 KB, and the pool a captured make gets."""

    def __init__(self, root, name, make_dir, built=None, style="fifo", token=None):
        self.work = root / name
        self.work.mkdir()
        (self.work / "Makefile").write_text(MAKEFILE)
        (self.work / "own.mk").write_text(f"MAKEFLAGS += -j4\n{MAKEFILE}")
        (self.work / "err").write_text("x" * 4096)
        self.env = jobserver_peak.clean_env([*([jobserver_peak.WRAPPERS] if built else []), make_dir])
        self.fd, self.fds, self.made = -1, (), []
        if built:
            os.mkfifo(self.work / "vault")
            self.fd = os.open(self.work / "vault", os.O_RDWR | os.O_NONBLOCK)
            os.write(self.fd, SEED)
            pool = os.fstat(self.fd)
            auth = f"fifo:{self.work / 'vault'}"
            if style == "pair":
                self.fds = (os.open(self.work / "vault", os.O_RDWR),)
                auth = f"{self.fds[0]},{self.fds[0]}"
            self.env.update(
                MAKEFLAGS=f" --jobserver-auth={auth}",
                LD_PRELOAD=built[1],
                BGA_TOKEN=token or built[0],
                BST_TRACE_JOBSERVER_POOL=f"{pool.st_dev}:{pool.st_ino}",
            )

    def start(self, step):
        made = subprocess.Popen(
            ["sh", "-c", step], cwd=self.work, env=self.env, pass_fds=self.fds, stderr=subprocess.DEVNULL
        )
        self.made.append(made)
        return made

    def left(self):
        count = array.array("i", [0])
        fcntl.ioctl(self.fd, termios.FIONREAD, count)
        return count[0]

    def home(self):
        """What is left once a relay beside the make had time to bring its last token: it may come after make's end."""
        end = time.monotonic() + 5
        while self.left() < len(SEED) and time.monotonic() < end:
            time.sleep(0.001)
        time.sleep(0.05)  # one too many would follow
        return self.left()

    def said(self):
        return (self.work / "err").read_text().lstrip("x")

    def close(self):
        for made in self.made:
            made.kill()
            made.wait()
        for fd in (self.fd, *self.fds):
            if fd >= 0:
                os.close(fd)


@pytest.fixture
def cell(tmp_path, make_dir):
    made = []

    def start(*args, **kwargs):
        made.append(_Cell(tmp_path, f"c{len(made)}", make_dir, *args, **kwargs))
        return made[-1]

    yield start
    for one in made:
        one.close()


@pytest.mark.parametrize("style", ["fifo", "pair"])
def test_a_make_past_its_file_limit_leaves_the_pool_whole(cell, tools_built, style):
    step = "ulimit -f 1; exec make loud >log"
    plain, pooled = cell(), cell(tools_built, style)
    bare = plain.start(step.replace("make", "make -j4"))
    held = pooled.start(step)
    assert bare.wait() == held.wait() == -signal.SIGXFSZ
    assert pooled.left() == len(SEED), "a dead make's tokens are lost to every later step"


def _waits(one, make):
    """Until all four jobs run and `make` sleeps: UX-4180, one that is still starting a job may be in malloc, which its
    handler calls too, and then make aborts, with no wrapper as well."""
    end, up = time.monotonic() + 30, one.work / "up"

    def there():
        state = pathlib.Path(f"/proc/{make.pid}/stat").read_text().rpartition(")")[2].split()[0]
        return up.exists() and up.stat().st_size == 4 and state == "S"

    while not there() and time.monotonic() < end:
        time.sleep(0.01)
    assert there(), "four jobs up, and make waiting for them"


def _up(pooled, goal="long"):
    """The make, once every token is out and it waits."""
    make = pooled.start(f"exec make {goal}")
    _waits(pooled, make)
    assert pooled.left() == 0, "three jobs up on three tokens"
    return make


def test_a_signal_is_sent_to_a_make_that_waits(cell, tools_built):
    """Jobs that are slow to start: the tokens are out long before."""
    pooled = cell(tools_built)
    slow = pooled.work / "slow"
    slow.write_text('#!/bin/sh\nsleep 0.3\nexec /bin/sh "$@"\n')
    slow.chmod(0o755)
    with open(pooled.work / "Makefile", "a") as handle:
        handle.write(f"SHELL = {slow}\n")
    _up(pooled)
    assert (pooled.work / "up").stat().st_size == 4


def test_a_second_signal_while_make_waits_loses_none(cell, tools_built):
    """Make's handler puts its signal at default and waits for the jobs: `deaf` ones outlive the first TERM."""
    pooled = cell(tools_built)
    make = _up(pooled, "deaf")
    make.send_signal(signal.SIGTERM)
    time.sleep(0.2)
    assert make.poll() is None and pooled.left() < len(SEED), "it waits, its tokens out"
    make.send_signal(signal.SIGTERM)
    assert make.wait() == -signal.SIGTERM
    assert pooled.left() == len(SEED)


def test_two_signals_that_wait_together_end_make_by_the_one_the_default_takes(cell, tools_built):
    ends = []
    for one, step in ((cell(), "exec make -j4 deaf"), (cell(tools_built), "exec make deaf")):
        make = one.start(step)
        _waits(one, make)
        for sig in (signal.SIGTERM, signal.SIGINT) * 2:
            make.send_signal(sig)
            time.sleep(0.06)
        ends.append(make.wait())
    assert ends[0] == ends[1] < 0 and one.left() == len(SEED), ends


RAISER = """
#define _GNU_SOURCE
#include <dlfcn.h>
#include <signal.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
extern char *program_invocation_short_name;
ssize_t write(int fd, const void *buf, size_t n)
{
    static int raised;
    struct stat st;
    ssize_t k = ((ssize_t (*)(int, const void *, size_t))dlsym(RTLD_NEXT, "write"))(fd, buf, n);
    if (n == 1 && !raised && !strcmp(program_invocation_short_name, "make") && !fstat(fd, &st) && S_ISFIFO(st.st_mode))
        raised = 1, kill(getpid(), SIGHUP);
    return k;
}
"""


def test_a_signal_between_a_tokens_byte_and_its_count_mints_none(cell, tools_built, tmp_path):
    cc, _ = prebuilt.compiler()
    (tmp_path / "raiser.c").write_text(RAISER)
    raiser = str(tmp_path / "raiser.so")
    subprocess.run([*cc, "-shared", "-fPIC", "-o", raiser, str(tmp_path / "raiser.c"), "-ldl"], check=True)
    pooled = cell(tools_built)
    pooled.env["LD_PRELOAD"] += f" {raiser}"
    make = _up(pooled)
    make.send_signal(signal.SIGQUIT)  # 4.4 leaves by exit, its tokens with it, no signal held there
    assert make.wait() == -signal.SIGHUP
    assert pooled.left() == len(SEED)


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT])
def test_a_make_a_signal_ends_leaves_the_pool_whole(cell, tools_built, sig):
    """UX-3066, for the signals make catches."""
    pooled = cell(tools_built)
    make = _up(pooled)
    make.send_signal(sig)
    assert make.wait() == (1 if sig == signal.SIGQUIT else -sig)
    assert pooled.left() == len(SEED)


def test_a_make_that_ends_by_itself_writes_each_token_once(cell, tools_built):
    pooled = cell(tools_built)
    assert pooled.start("exec make long").wait() == 0
    assert pooled.left() == len(SEED)


@pytest.mark.parametrize("args", ["-j4", "-j1", "-j4 -Otarget", "-j4 -Orecurse", "-f own.mk"])
def test_makes_own_width_line_never_ends_a_step_that_prints_nothing(cell, tools_built, args):
    step = f"ulimit -f 1; exec make {args} quiet 2>>err"
    plain, pooled = cell(), cell(tools_built)
    assert (plain.start(step).wait(), pooled.start(step).wait()) == (0, 0)
    assert pooled.said() == plain.said() == "" and pooled.home() == len(SEED)


def test_a_make_left_beside_the_pool_keeps_both(cell, tools_built):
    """`BST_TRACE_JOBSERVER_SUBPOOL=off`: nothing is gated, and the step still ends as with no capture."""
    pooled = cell(tools_built)
    pooled.env["BST_TRACE_JOBSERVER_SUBPOOL"] = "off"
    assert pooled.start("ulimit -f 1; exec make -j4 quiet 2>>err").wait() == 0
    assert pooled.home() == len(SEED)
    make = _up(pooled)
    make.send_signal(signal.SIGTERM)
    assert make.wait() == -signal.SIGTERM and pooled.left() == len(SEED)


@pytest.mark.parametrize("sync", ["", "-Otarget"])
def test_a_make_in_another_makes_pool_still_prints_its_width_line(cell, tools_built, sync):
    """There the pool is the outer make's own: the line stands with no capture too."""
    plain, pooled = cell(), cell(tools_built)
    for one in (plain, pooled):
        assert one.start(f"exec make -j4 {sync} nested 2>>err").wait() == 0
    assert pooled.said().count("forced in submake") == plain.said().count("forced in submake") == 1, pooled.said()


def test_the_gates_own_line_never_ends_a_make(cell, tools_built):
    """The probe is answered, the relay's exec is refused: the gate says so on a stderr past the limit."""
    pooled = cell(tools_built, token="/bin/false")
    real = "ulimit -f 1; PATH=$REAL; exec make -j4 quiet"
    pooled.env["REAL"] = os.pathsep.join(pooled.env["PATH"].split(os.pathsep)[1:])
    assert pooled.start(real + " 2>open").wait() == 0
    assert "the gate cannot start" in (pooled.work / "open").read_text(), "the cell reaches the gate's line"
    assert pooled.start(real + " 2>>err").wait() == 0
