"""UX-2012: a descriptor the trust rule refuses is never read as a pool, with or without /proc.

An auth `bga_trusted` refuses becomes `--jobserver-auth=-2,-2` and make keeps its own argv, so it runs as with that
pool's fds closed: its own `-j1`, or its argv `-jN`. With no /proc (`unshare -m`, a tmpfs over it) the
`fifo:/proc/self/fd/N` a shim writes is read as the pair `N,N` and judged by `bga-token check`, as with /proc.

The cells: fd 700 a regular file of 50 `+`, an empty file, /dev/null, a socket (refused: a wrapped `make -j3` of three
`+` lines of 12 jobs peaks at 3, runs 36 of 36 and logs 36 to fd 3, where main reads the file's bytes as tokens),
with no `-j` it runs one job at a time, a `make -j2` rendezvous below a refused pool still meets itself, and the shim's
O_RDWR FIFO is still a pool. A seeded walk draws the class, /proc, helper, gate, make, line, depth, stdin and
MAKEFLAGS. Every gated cell preloads `jsgate.so` and first asserts `bga-token gate` says yes for its make.
"""

import collections
import functools
import os
import pathlib
import random
import subprocess
import sys
import tempfile

import pytest
import token_fault

from tests import jobserver_peak
from tools import compat_clients, nix_store_fetch
from tools.native_trace import prebuilt

pytestmark = pytest.mark.timeout(300)
WRAPPERS = jobserver_peak.WRAPPERS
COMMON = WRAPPERS / "_common.sh"
STORES = {
    "4.2.1": lambda: nix_store_fetch.PINS["x86_64"]["paths"]["make-4.2"]["store_path"],
    "4.3": lambda: jobserver_peak.MAKE_43,
    "4.4.1": lambda: compat_clients.PINS["make"][0],
}
JOB = 'echo "$$(date +%s.%N) +1" >> $(LOG); sleep 0.15; echo "$$(date +%s.%N) -1" >> $(LOG)'
JOBS, LINES = 12, 3
ALL = JOBS * LINES
# Python run inside the launcher, with `os`, `socket`, `work` (a directory) and `put(fd, n)` (fd on n, inheritable).
FIFO = "os.mkfifo(work + '/{n}'); k{n} = os.open(work + '/{n}', os.O_RDWR)\n"
CLASSES = {  # name: (setup, auth, trusted)
    "unopened": ("pass", "700,700", False),
    "file": (
        "open(work + '/f', 'w').write('+' * 50); put(os.open(work + '/f', os.O_RDWR), 700)", "700,700", False),
    "empty": ("open(work + '/f', 'w'); put(os.open(work + '/f', os.O_RDWR), 700)", "700,700", False),
    "null": ("put(os.open('/dev/null', os.O_RDWR), 700)", "700,700", False),
    "socket": ("a, b = socket.socketpair(); put(a.fileno(), 700)", "700,700", False),
    "unrelated": (FIFO.format(n="u") + "put(ku, 700)", "700,700", True),
    "rwfifo": (FIFO.format(n="p") + "os.write(kp, b'+++'); put(kp, 700)", "700,700", True),
    "pair": ("r, w = os.pipe(); put(r, 700); put(w, 701)", "700,701", True),
    "rwpipe": ("r, w = os.pipe(); put(os.open('/proc/self/fd/%d' % r, os.O_RDWR), 700)", "700,700", True),
}  # fmt: skip
LAUNCH = r"""
import os, socket, sys
cls, work = sys.argv[1], sys.argv[2]
def put(fd, n):
    os.dup2(fd, n)
    os.set_inheritable(n, True)
exec(sys.argv[3])
if os.environ.get("BGA_TEST_LOGFD"):
    os.dup2(int(os.environ.pop("BGA_TEST_LOGFD")), int(os.environ.pop("BGA_TEST_LOGN", "3")))
    os.set_inheritable(int(os.environ.get("BGA_TEST_LOGN", "3")), True)
if os.environ.pop("BGA_TEST_NOSTDIN", ""):
    os.close(0)
os.execvp(sys.argv[4], sys.argv[4:])
"""


@pytest.fixture(scope="module")
def gate(tmp_path_factory):
    cc, reason = prebuilt.compiler()
    assert cc, reason
    out = tmp_path_factory.mktemp("jsgate") / "jsgate.so"
    built = subprocess.run(prebuilt.jsgate_argv(cc, str(out)), capture_output=True, text=True)
    assert built.returncode == 0, built.stderr
    return str(out)


@pytest.fixture(scope="module")
def helper():
    path = token_fault.build_helper()
    if path is None:
        pytest.fail("this tree's token.c did not build")
    return path


@pytest.fixture(scope="module")
def make_dirs(tmp_path_factory):
    """`make_dirs(version)`: a directory whose `make` is that pinned version's shim."""
    staged = {}

    def stage(version):
        if version not in staged:
            d = tmp_path_factory.mktemp(f"make-{version}")
            (d / "make").symlink_to(jobserver_peak.pinned_make(STORES[version]()))
            staged[version] = d
        return staged[version]

    return stage


NO_UNSHARE = "no private mount namespace for the descriptor guard's no-/proc cells (unshare -m, a tmpfs over /proc)"


@functools.cache
def _unshare_works():
    probe = subprocess.run(
        ["unshare", "-m", "sh", "-c", "mount -t tmpfs none /proc && [ ! -e /proc/self/fd ]"],
        capture_output=True,
        check=False,
    )
    return probe.returncode == 0


def _need_unshare():
    if not _unshare_works():
        pytest.skip(NO_UNSHARE)


def _env(*dirs):
    env = jobserver_peak.clean_env([WRAPPERS, *dirs])
    for name in [n for n in env if n.startswith(("BGA_", "BST_TRACE_")) or n in ("LD_PRELOAD", "MAKE", "MAKEFLAGS")]:
        env.pop(name)  # what another test left in this worker's environment is no part of the cell
    return env


def _gate_says_yes(helper, gate, make_dir, work):
    """`bga-token gate make -- <make>`, jsgate.so loaded, a FIFO auth in MAKEFLAGS: exit 0 is that it would gate it."""
    os.mkfifo(work / "gatefifo")
    env = _env()
    env.update(
        LD_PRELOAD=gate,
        BGA_TOKEN=helper,
        MAKEFLAGS=f" --jobserver-auth=fifo:{work / 'gatefifo'}",
    )
    real = str(make_dir / "make")
    done = subprocess.run([helper, "gate", "make", "--", real], env=env, capture_output=True, timeout=30)
    assert done.returncode == 0, f"bga-token gate answered no for {real}: {done.stderr!r}"


def _launch(work, cls, cmd):
    script = work / "launch.py"
    script.write_text(LAUNCH)
    return [sys.executable, "-I", str(script), cls, str(work), CLASSES[cls][0], *cmd]


def _unshared(cmd):
    """`cmd` in a mount namespace whose /proc is an empty tmpfs: `/dev/fd` and `/proc/self/fd/N` resolve to nothing."""
    return [
        "unshare",
        "-m",
        "sh",
        "-c",
        'mount -t tmpfs none /proc && exec "$@"',
        "sh",
        *cmd,
    ]


Result = collections.namedtuple("Result", "rc peak ran err logged")
STRIP = {"kept": "", "emptied": "MAKEFLAGS= ", "unset": "env -u MAKEFLAGS "}


def cell(
    tmp_path, make_dir, helper, cls, *, inner="", proc=False, gate=None, plus="+", depth=1, nostdin=False,
    mf="kept", outer=LINES, flags=None, with_helper=True, logn=3, jobs=JOBS,
):  # fmt: skip
    """One wrapped `make -j{outer}` of {LINES} lines of 12 jobs under fd 700 of class `cls`; each job logs to fd 3."""
    if not proc:
        _need_unshare()
    work = pathlib.Path(tempfile.mkdtemp(dir=tmp_path))
    log = work / "jobs.log"
    names = " ".join(f"t{i}" for i in range(jobs))
    (work / "in.mk").write_text(f"J := {names}\nall: $(J)\n$(J): ; @{JOB}; echo x >&{logn}\n.PHONY: all $(J)\n")
    subs = " ".join(f"s{i}" for i in range(LINES))
    strip = STRIP[mf]
    line = f"{plus}@{strip}make --no-print-directory -f in.mk LOG={log} {inner}"
    (work / "o.mk").write_text(f"all: {subs}\n{subs}: ; {line}\n.PHONY: all {subs}\n")
    width = [f"-j{outer}"] if outer else []
    top = ["-f", "o.mk", *width]
    if depth == 2:
        (work / "top.mk").write_text(f"all: ; {plus}@{strip}make --no-print-directory -f o.mk {' '.join(width)}\n")
        top = ["-f", "top.mk"]
    env = _env(make_dir)
    if with_helper:
        env["BGA_TOKEN"] = helper
    auth = CLASSES[cls][1]
    env["MAKEFLAGS"] = flags if flags is not None else f" --jobserver-auth=fifo:/proc/self/fd/{auth.split(',')[0]}"
    if gate:
        _gate_says_yes(helper, gate, make_dir, work)
        env["LD_PRELOAD"] = gate
    logr, logw = os.pipe()
    env.update(BGA_TEST_LOGFD=str(logw), BGA_TEST_LOGN=str(logn))
    if nostdin:
        env["BGA_TEST_NOSTDIN"] = "1"
    cmd = ["make", *top]
    cmd = _launch(work, cls, cmd if proc else _unshared(cmd))
    try:
        run = subprocess.run(
            cmd, cwd=work, env=env, capture_output=True, text=True, timeout=120,
            pass_fds=(logw,),
        )  # fmt: skip
    finally:
        os.close(logw)
    os.set_blocking(logr, False)
    try:
        logged = len(os.read(logr, 1 << 20))
    except BlockingIOError:
        logged = 0
    os.close(logr)
    if not log.exists():
        return Result(run.returncode, 0, 0, run.stderr, logged // 2)
    top_width, widths, running = jobserver_peak.peak(log)
    assert running == 0, f"a job started and never ended: {run.stderr}"
    return Result(run.returncode, top_width, len(widths), run.stderr, logged // 2)


REFUSED = ["file", "empty", "null", "socket"]


@pytest.mark.parametrize("inner", ["", "-j8"], ids=["no -j", "-j8"])
@pytest.mark.parametrize("version", ["4.2.1", "4.4.1"])
@pytest.mark.parametrize("cls", REFUSED)
def test_a_refused_descriptor_with_no_proc_is_never_read_as_tokens(tmp_path, make_dirs, helper, cls, version, inner):
    """Main read the file's 50 `+` as tokens: every job at once. Now make is given -2,-2 and runs at its own -j3."""
    got = cell(tmp_path, make_dirs(version), helper, cls, inner=inner)
    assert (got.rc, got.peak, got.ran, got.logged) == (0, LINES, ALL, ALL), (
        cls,
        version,
        inner,
        got.err,
    )


@pytest.mark.parametrize("with_helper", [True, False], ids=["helper", "no helper"])
@pytest.mark.parametrize("version", ["4.2.1", "4.4.1"])
@pytest.mark.parametrize("cls", REFUSED)
def test_a_make_with_no_j_below_a_refused_descriptor_runs_one_job_at_a_time(
    tmp_path, make_dirs, helper, cls, version, with_helper
):
    """With no argv width the refused auth is all make reads: -2,-2 is its own -j1 (main: the bytes are its tokens)."""
    got = cell(tmp_path, make_dirs(version), helper, cls, outer=None, with_helper=with_helper)
    assert (got.rc, got.peak, got.ran, got.logged) == (0, 1, ALL, ALL), (
        cls,
        version,
        with_helper,
        got.err,
    )


@pytest.mark.parametrize("version", ["4.2.1", "4.4.1"])
def test_the_shims_own_fifo_with_no_proc_is_still_a_pool(tmp_path, make_dirs, helper, version):
    """The control: an O_RDWR FIFO on 700 is a pool (peak <= 4 as main), so the refusal is not a refusal of all."""
    got = cell(tmp_path, make_dirs(version), helper, "rwfifo")
    assert got.rc == 0 and got.ran == ALL and got.peak <= LINES + 1, (version, got)


RV = "all: server client\nserver: ; @rm -f f; mkfifo f; read x < f; echo got $$x\nclient: ; @sleep 0.3; echo hi > f\n"


def _rendezvous(tmp_path, make_dir, helper, shape):
    """A two-job make whose server reads a FIFO its client writes, `make -j2`: it needs both jobs at once."""
    work = pathlib.Path(tempfile.mkdtemp(dir=tmp_path))
    (work / "rv.mk").write_text(RV + ".PHONY: all server client\n")
    env = _env(make_dir)
    env["BGA_TOKEN"] = helper
    if shape == "closed":
        env["MAKEFLAGS"] = " --jobserver-auth=8,8"
        cmd = ["make", "-s", "-f", "rv.mk", "-j2"]
    else:
        os.mkfifo(work / "pool")
        hold = os.open(work / "pool", os.O_RDWR)
        os.write(hold, b"+++")
        env["MAKEFLAGS"] = f" --jobserver-auth=fifo:{work / 'pool'}"
        (work / "top.mk").write_text("all: ; @make -s -f rv.mk -j2\n")
        cmd = ["make", "-s", "-f", "top.mk", "-j4"]
    proc = subprocess.Popen(
        cmd,
        cwd=work,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    try:
        proc.communicate(timeout=8)
        return proc.returncode
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, 9)  # the hung server and client go with it
        proc.communicate()
        return None


@pytest.mark.parametrize("shape", ["closed", "a plain line"])
def test_a_refused_pool_leaves_make_its_own_argv_width(tmp_path, make_dirs, helper, shape):
    """`make -j2` below closed `8,8`, and as a wrapped 4.2.1's plain line below a pool: its server and client meet."""
    assert _rendezvous(tmp_path, make_dirs("4.2.1"), helper, shape) == 0, (
        "the two-job rendezvous hung: the width was lost"
    )


def draw(seed):
    """One seed's cell, from `random.Random(seed)`: fd 700's class, /proc, helper, gate, make, line, depth, stdin, MAKEFLAGS."""
    rng = random.Random(seed)
    proc = rng.random() < 0.5
    gate = proc and rng.random() < 0.5
    return dict(
        cls=rng.choice(["unopened", *REFUSED, "unrelated", "rwfifo"]),
        version=rng.choice(["4.2.1", "4.3", "4.4.1"]),
        proc=proc,
        gate=gate,
        with_helper=gate or rng.random() < 0.7,
        plus=rng.choice(["+", ""]),
        depth=rng.choice([1, 2]),
        nostdin=not gate and rng.random() < 0.3,  # a gated make with fd 0 closed is UX-2059's
        mf=rng.choice(["kept", "kept", "emptied", "unset"]),
        inner=rng.choice(["", "-j8"]),
        outer=rng.choice([2, 3, 4]),
    )


@pytest.mark.parametrize("seed", range(40))
def test_a_seeded_walk_over_fd_700s_class_runs_every_job_inside_its_pool(tmp_path, make_dirs, helper, gate, seed):
    """Every job runs, a log pipe on fd 3 is whole, and no make runs wider than its own `-j` (the pool's, when it is one)."""
    d = draw(seed)
    version = d.pop("version")
    d["gate"] = gate if d["gate"] else None
    got = cell(tmp_path, make_dirs(version), helper, d.pop("cls"), **d)
    where = f"seed {seed} {version} {d}"
    assert got.rc == 0, f"{where}: rc {got.rc}\n{got.err}"
    assert (got.ran, got.logged) == (ALL, ALL), f"{where}: {got.ran} jobs run, {got.logged} logged\n{got.err}"
    wide = (
        d["outer"] * (8 if d["inner"] else 1) + 1
    )  # a make with `-j8` of its own runs at 8; the others share one pool
    assert got.peak <= wide, f"{where}: peak {got.peak} past {wide}\n{got.err}"
