"""UX-2012, UX-2013: a descriptor the trust rule refuses is never read as a pool.

The wrapper's `bga_trusted` is the one rule (UX-2059's `pair_trusted` in C): one FIFO, R readable and W writable by
access mode, R == W only for O_RDWR, no O_PATH. An auth it refuses becomes `--jobserver-auth=-2,-2` and make keeps
its own argv, so it runs as with that pool's fds closed. With no /proc (`unshare -m`, or `-r -m` for a non-root runner, a tmpfs over it) the
`fifo:/proc/self/fd/N` a shim writes is read as the pair `N,N` and judged by `bga-token check`.

The cells: fd 700 a regular file of 50 `+`, an empty file, /dev/null, a socket, a write end whose reader is closed
(refused: peak 3, 36 of 36 jobs, rc 0 where main reads the file's bytes as tokens or stops at EBADF), and the shim's
O_RDWR FIFO (trusted: peak <= 4). A seeded walk draws the class, /proc, helper, gate, make, line, depth, stdin and
MAKEFLAGS. The verdict table runs 27 classes through dash, bash, the no-/proc shell and `bga-token check`. Every gated
cell preloads `jsgate.so` and first asserts `bga-token gate` says yes for its make. Under a soft fd limit of 64 with
3..63 taken but one or two, fd 1 closed, a gated 4.3 or 4.4.1 whose pool jsgate cannot lift above 2 keeps plain
make's placement (UX-2063: it fails open) and runs its four jobs, rc 0, as plain.
"""

import collections
import functools
import os
import pathlib
import random
import re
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
    # UX-2013: the access mode of each end.
    "rpipe": ("r, w = os.pipe(); put(r, 700); os.close(w)", "700,700", False),
    "wpipe": ("r, w = os.pipe(); put(w, 700); os.close(r)", "700,700", False),
    "wpipe2": ("r, w = os.pipe(); put(w, 700); put(w, 701)", "700,701", False),
    "swapped": ("r, w = os.pipe(); put(w, 700); put(r, 701)", "700,701", False),
    "rpipe2": ("r, w = os.pipe(); put(r, 700); put(r, 701)", "700,701", False),
    "rofifo": (
        FIFO.format(n="p") + "put(os.open(work + '/p', os.O_RDONLY | os.O_NONBLOCK), 700)", "700,700", False),
    "wofifo": (
        FIFO.format(n="p") + "put(os.open(work + '/p', os.O_WRONLY | os.O_NONBLOCK), 700)", "700,700", False),
    "opath": (FIFO.format(n="p") + "put(kp, 701); put(os.open(work + '/p', os.O_PATH), 700)", "700,701", False),
    "zero_w": ("r, w = os.pipe(); put(r, 700); os.dup2(w, 0)", "700,0", True),
    "zero_rw": (FIFO.format(n="p") + "os.dup2(kp, 0)", "0,0", True),
    "zero_r_wend": ("r, w = os.pipe(); os.dup2(w, 0); put(w, 701)", "0,701", False),
    "zero_pool": ("r, w = os.pipe(); os.dup2(r, 0); put(w, 703)", "0,703", True),
    "w_at2": ("r, w = os.pipe(); put(r, 700); os.dup2(w, 2)", "700,2", True),
    "r_at2": ("r, w = os.pipe(); put(r, 700); os.dup2(r, 2)", "700,2", False),
    "w_at1": ("r, w = os.pipe(); put(r, 700); os.dup2(w, 1)", "700,1", True),
    "fd9_busy": (
        "put(os.open(work + '/lock', os.O_WRONLY | os.O_CREAT), 9); r, w = os.pipe(); os.dup2(r, 0); put(w, 703)",
        "0,703", True),
    "pair_at_9": (FIFO.format(n="p") + "put(kp, 9)", "9,9", True),
    "logpipe": ("r, w = os.pipe(); put(w, 5)", "5,5", False),
}  # fmt: skip
# The pair rule's access-mode clauses are UX-2013's; the first nine classes are UX-2012's.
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
def _unshare_argv():
    """`unshare -m`, or `unshare -r -m` where only a user namespace is allowed (a non-root runner); None where neither."""
    for argv in (["unshare", "-m"], ["unshare", "-r", "-m"]):
        probe = subprocess.run(
            [*argv, "sh", "-c", "mount -t tmpfs none /proc && [ ! -e /proc/self/fd ]"], capture_output=True, check=False
        )
        if probe.returncode == 0:
            return argv
    return None


def _need_unshare():
    if _unshare_argv() is None:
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
        *_unshare_argv(),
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
WRONG_END = ["wpipe", "rpipe"]


@pytest.mark.parametrize("inner", ["", "-j8"], ids=["no -j", "-j8"])
@pytest.mark.parametrize("version", ["4.2.1", "4.4.1"])
@pytest.mark.parametrize("cls", [*REFUSED, *WRONG_END])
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
@pytest.mark.parametrize("cls", [*REFUSED, *WRONG_END])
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
    """The control: an O_RDWR FIFO on 700 is a pool of 3 tokens and the implicit slot (peak 4 as main); a refusal reads 3."""
    got = cell(tmp_path, make_dirs(version), helper, "rwfifo")
    assert got.rc == 0 and got.ran == ALL and LINES < got.peak <= LINES + 1, (version, got)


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
        cls=rng.choice(["unopened", *REFUSED, *WRONG_END, "unrelated", "rwfifo"]),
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


def walk_bound(d, cls):
    """The widest an honest seed runs (480 seeds measured): the pool when a gated `+` line shares a trusted one; else a
    make's own `-j8` is its own width (3 lines of 8, as plain make); else `+` lines share the top make's pool and the
    rest each run their own -j1 (+1: the top make)."""
    lines = 3 if CLASSES[cls][2] else min(d["outer"], LINES)
    if CLASSES[cls][2] and d["gate"] and d["plus"] == "+" and d["mf"] == "kept":
        return LINES + 1
    if d["inner"]:
        return lines * 8
    shared = d["plus"] == "+" and d["mf"] == "kept"
    return max(d["outer"], LINES + 1 if CLASSES[cls][2] else 0) + 1 if shared else lines + 1


@pytest.mark.parametrize("seed", [*range(40), 257, 340])  # the last two: a gated `+` line below a trusted pool
def test_a_seeded_walk_over_fd_700s_class_runs_every_job_inside_its_pool(tmp_path, make_dirs, helper, gate, seed):
    """Every job runs, a log pipe on fd 3 is whole, and no make runs wider than its own `-j` (the pool's, when it is one)."""
    d = draw(seed)
    version = d.pop("version")
    d["gate"] = gate if d["gate"] else None
    cls = d.pop("cls")
    got = cell(tmp_path, make_dirs(version), helper, cls, **d)
    where = f"seed {seed} {version} {d}"
    assert got.rc == 0, f"{where}: rc {got.rc}\n{got.err}"
    assert (got.ran, got.logged) == (ALL, ALL), f"{where}: {got.ran} jobs run, {got.logged} logged\n{got.err}"
    wide = walk_bound(d, cls)
    assert got.peak <= wide, f"{where}: peak {got.peak} past {wide}\n{got.err}"


# --- UX-2013 cells ---
JUDGE = 'bga_tool=make; set -eu; . "%s"; if bga_trusted "$1"; then v=T; else v=F; fi; echo $v > "$2"; readlink /proc/self/fd/9 >> "$2" || :'
READERS = ["dash", "bash", "noproc dash", "noproc bash", "check", "noproc check"]


def _verdict(tmp_path, helper, cls, reader):
    """T or F, and where fd 9 points after: the wrapper's rule in a shell (with or without /proc), or the helper's."""
    if reader.startswith("noproc"):
        _need_unshare()
    work = pathlib.Path(tempfile.mkdtemp(dir=tmp_path))
    auth = CLASSES[cls][1]
    env = _env()
    env["BGA_TOKEN"] = helper
    shell = reader.split()[-1]
    if shell == "check":
        env["MAKEFLAGS"] = f" --jobserver-auth={auth}"
        cmd = [helper, "check"]
    else:
        cmd = [shell, "-c", JUDGE % COMMON, "x", auth, str(work / "said")]
    cmd = _launch(work, cls, _unshared(cmd) if reader.startswith("noproc") else cmd)
    done = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=60, check=False)
    if shell == "check":
        said = re.search(r"^verdict\t(.*)$", done.stdout, re.M)
        return ("T" if said and said.group(1) in ("trusted", "reopen failed") else "F"), ""
    said = (work / "said").read_text().split() if (work / "said").exists() else []
    assert said and said[0] in "TF", f"{cls} {reader}: {said!r} {done.stderr!r}"
    return said[0], said[1] if len(said) > 1 else ""


CELLS = [
    (cls, reader)
    for cls in sorted(CLASSES)
    for reader in READERS
    if not (reader.endswith("check") and (cls == "unopened" or set(CLASSES[cls][1].split(",")) & {"1", "2"}))
]  # the helper's answer goes to fd 1: a class that puts the pool there has no reader of that answer


@pytest.mark.parametrize("cls, reader", CELLS)
def test_every_reader_gives_the_trust_rules_verdict_on_every_class(tmp_path, helper, cls, reader):
    """dash, bash, the shell with no /proc (which asks the helper) and `bga-token check` agree with `pair_trusted`."""
    got, nine = _verdict(tmp_path, helper, cls, reader)
    assert got == ("T" if CLASSES[cls][2] else "F"), f"{cls} on {reader}: {got}"
    if cls == "fd9_busy" and reader in ("dash", "bash"):
        assert nine.endswith("/lock"), f"the dup on fd 9 was left behind: fd 9 is {nine!r}"


@pytest.mark.parametrize("gated", [True, False], ids=["gated", "plain"])
@pytest.mark.parametrize("version", ["4.2.1", "4.3"])
def test_a_log_pipe_named_by_the_auth_is_never_read_as_a_pool(tmp_path, make_dirs, helper, gate, version, gated):
    """`--jobserver-auth=5,5` with fd 5 a log pipe's write end, /proc present: the log is whole and rc 0."""
    got = cell(
        tmp_path, make_dirs(version), helper, "logpipe", proc=True, gate=gate if gated else None, logn=5,
        flags=" --jobserver-auth=5,5",
    )  # fmt: skip
    assert (got.rc, got.ran, got.logged) == (0, ALL, ALL), got.err


@pytest.mark.parametrize("version", ["4.3", "4.4.1"])
def test_a_write_end_on_fd_0_named_as_the_read_end_is_refused(tmp_path, make_dirs, helper, version):
    """`0,701` with fd 0 a write end: refused, so make runs its own -j1 (main: rc 2 with 1 of the jobs run)."""
    got = cell(
        tmp_path,
        make_dirs(version),
        helper,
        "zero_r_wend",
        proc=True,
        outer=None,
        flags=" --jobserver-auth=0,701",
    )
    assert (got.rc, got.ran, got.peak) == (0, ALL, 1), got.err


# A soft fd limit LIMIT, fds 3..LIMIT-FREE-1 /dev/null and fd 1 closed, then exec argv[3:].
CROWD = (
    "import os, resource, sys\n"
    "limit, free = int(sys.argv[1]), int(sys.argv[2])\n"
    "resource.setrlimit(resource.RLIMIT_NOFILE, (limit, resource.getrlimit(resource.RLIMIT_NOFILE)[1]))\n"
    "for fd in range(3, limit - free): os.dup2(0, fd)\n"
    "os.close(1)\n"
    "os.execv(sys.argv[3], sys.argv[3:])\n"
)


@pytest.mark.parametrize("free", [1, 2], ids=["no fd to lift to", "one fd to lift to"])
@pytest.mark.parametrize("version", ["4.3", "4.4.1"])
def test_a_pool_with_no_fd_above_stdio_keeps_plain_makes_place(tmp_path, make_dirs, gate, version, free):
    """UX-2063: make's pool on fd 1 and one free fd >= 3 (its other end): the lift fails open, rc 0 as plain."""
    (tmp_path / "M").write_text("J := a b c d\nall: $(J)\n$(J): ; @sleep 0.2; touch $@.ran\n")
    (tmp_path / "crowd.py").write_text(CROWD)
    arms = []
    for preload in (None, gate):
        env = _env(make_dirs(version))
        if preload:
            env["LD_PRELOAD"] = preload
        argv = [sys.executable, "crowd.py", "64", str(free), str(make_dirs(version) / "make"), "-f", "M", "-j4"]
        proc = subprocess.run(
            argv, cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL
        )
        ran = [p.unlink() for p in tmp_path.glob("*.ran")]
        arms.append((proc.returncode, len(ran), proc.stderr.strip()))
    assert arms[0] == arms[1] == (0, 4, ""), arms
