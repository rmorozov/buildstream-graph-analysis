"""UX-2232, UX-2234: a signal to bst's keeper, or to its child before bst's exec, ends with one byte on D.

Each cell runs the real keeper over a stand-in bst that arms C with `A` as bst_patch does and traps INT and TERM, so
`K` is an ended bst that had started and `N` one that never did. The signals are this file's own list, checked against
what the kernel does by default, so one dropped from `keeper.SIGNALS` is red here and not a missing cell.
"""

import contextlib
import json
import os
import pathlib
import select
import signal
import subprocess
import sys
import time

import pytest

from tools.jobserver import keeper

pytestmark = pytest.mark.timeout(120)
REPO = pathlib.Path(__file__).resolve().parents[2]
CPYTHON_IGNORES = {signal.SIGPIPE, signal.SIGXFSZ}

BST = """
import os, signal, sys, time
tmp = sys.argv[1]
def ends(sig, _):
    with open(tmp + "/trap", "a") as f:
        f.write(signal.Signals(sig).name)
    sys.exit(3)
signal.signal(signal.SIGTERM, ends), signal.signal(signal.SIGINT, ends)
c = int(os.environ["BGA_KEEPER_CLEAN"].split(":")[0])
os.write(c, b"A")
open(tmp + "/up", "w").close()
"""
#: Naps: a signal between the last bytecode and a long sleep is handled only when that sleep ends.
RUNS = BST + "while True: time.sleep(0.2)\n"
#: The keeper started with one of its functions replaced by `{patch}`, which may read `tmp`.
BOOT = """
import os, sys, time
sys.path.insert(0, {tools!r})
import keeper
tmp = {tmp!r}
{patch}
sys.exit(keeper.main(sys.argv[1:]))
"""


def _until(path):
    deadline = time.monotonic() + 60
    while not path.exists():
        assert time.monotonic() < deadline, f"{path.name} never came"
        time.sleep(0.01)


@pytest.fixture
def start(tmp_path):
    """`start(launch, patch, **popen)`: a keeper, and `end()` its `(exit code, D's bytes, what bst's trap wrote)`."""
    procs, fds = [], []

    def begin(launch, patch=None, **popen):
        r, w = os.pipe()
        fds.append(r)
        argv, extra = keeper.spawn_argv(launch, w)
        if patch is not None:
            boot = BOOT.format(tools=str(REPO / "tools/jobserver"), tmp=str(tmp_path), patch=patch)
            argv = [sys.executable, "-I", "-c", boot, str(w)]
        proc = subprocess.Popen(argv, env={**os.environ, **extra}, pass_fds=(w,), start_new_session=True, **popen)
        procs.append(proc)
        os.close(w)

        def end():
            rc, trap = proc.wait(timeout=30), tmp_path / "trap"
            return rc, os.read(r, 8), trap.read_text() if trap.exists() else ""

        end.ready = lambda seconds: bool(select.select([r], [], [], seconds)[0])
        return proc, end

    yield begin
    for proc in procs:  # bst goes with it: PR_SET_PDEATHSIG
        proc.kill()
        proc.wait()
        if proc.stderr:
            proc.stderr.close()
    for fd in fds:
        os.close(fd)


def _bst(tmp_path, code=RUNS):
    return [sys.executable, "-c", code, str(tmp_path)]


# -- UX-2234: to the keeper ------------------------------------------------------------------------------------------

DEFAULTS = """
import json, os, resource, signal
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
ends = []
for sig in signal.valid_signals() - {signal.SIGKILL, signal.SIGSTOP}:
    pid = os.fork()
    if pid == 0:
        signal.signal(sig, signal.SIG_DFL)
        signal.pthread_sigmask(signal.SIG_SETMASK, [])
        os.kill(os.getpid(), sig)
        os._exit(0)
    status = os.waitpid(pid, os.WUNTRACED)[1]
    if os.WIFSTOPPED(status):
        os.kill(pid, signal.SIGKILL)
        os.waitpid(pid, 0)
    elif os.WIFSIGNALED(status):
        ends.append(int(sig))
print(json.dumps(ends))
"""


def test_signals_are_the_ones_the_kernel_ends_a_process_by():
    """PIPE and XFSZ stay out: ignored but blocked, the keeper's own write to a dead stderr would queue one."""
    done = subprocess.run([sys.executable, "-I", "-c", DEFAULTS], capture_output=True, text=True, check=True)
    ends = {signal.Signals(sig) if sig in list(signal.Signals) else sig for sig in json.loads(done.stdout)}

    assert set(keeper.SIGNALS) == ends - CPYTHON_IGNORES | {signal.SIGCHLD}


ENDING = [
    signal.SIGHUP, signal.SIGINT, signal.SIGQUIT, signal.SIGILL, signal.SIGTRAP, signal.SIGABRT, signal.SIGBUS,
    signal.SIGFPE, signal.SIGSEGV, signal.SIGUSR2, signal.SIGALRM, signal.SIGTERM, signal.SIGSTKFLT, signal.SIGXCPU,
    signal.SIGVTALRM, signal.SIGPROF, signal.SIGIO, signal.SIGPWR, signal.SIGSYS, signal.SIGRTMIN, signal.SIGRTMAX,
]  # fmt: skip


@pytest.mark.parametrize("sig", ENDING, ids=lambda sig: sig.name)
def test_a_signal_to_the_keeper_runs_bsts_trap_and_writes_a_byte(tmp_path, start, sig):
    proc, end = start(_bst(tmp_path))
    _until(tmp_path / "up")
    proc.send_signal(sig)

    assert end() == (3, b"K", "SIGINT" if sig == signal.SIGINT else "SIGTERM")


def test_every_real_time_signal_reaches_bst_as_term(tmp_path, start):
    """One keeper takes the whole range in turn, over a bst that outlives a TERM."""
    proc, end = start(_bst(tmp_path, RUNS.replace("    sys.exit(3)\n", "")))
    _until(tmp_path / "up")
    trap, taken = tmp_path / "trap", 0
    for sig in range(signal.SIGRTMIN, signal.SIGRTMAX + 1):
        proc.send_signal(sig)
        taken += 1
        deadline = time.monotonic() + 30
        while not trap.exists() or trap.read_text() != "SIGTERM" * taken:
            assert proc.poll() is None and time.monotonic() < deadline, f"signal {sig}: {trap.read_text()}"
            time.sleep(0.005)
    proc.send_signal(signal.SIGUSR1)

    assert end() == (-signal.SIGKILL, b"K", "SIGTERM" * taken)


@pytest.mark.parametrize("sig", [signal.SIGINT, signal.SIGQUIT, signal.SIGTERM], ids=lambda sig: sig.name)
def test_a_signal_held_from_before_the_keepers_start_reaches_bst(start, sig):
    """The launcher's mask holds it across the keeper's exec; `main` takes it once bst has started."""
    before = signal.pthread_sigmask(signal.SIG_BLOCK, [sig])
    try:
        proc, end = start(["sleep", "300"])
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, before)
    proc.send_signal(sig)

    assert end() == (-signal.SIGINT if sig == signal.SIGINT else -signal.SIGTERM, b"N", "")


SAYS = """
real, rounds = keeper._reap, []
def reap(pid):
    keeper.say("a line no one reads")
    rounds.append(1)
    if len(rounds) == 5:
        open(tmp + "/said", "w").close()
    return real(pid)
keeper._reap = reap
"""


def test_the_keepers_own_write_to_a_dead_stderr_never_reaches_bst(tmp_path, start):
    waits = 'while not os.path.exists(tmp + "/said"): time.sleep(0.01)\nos.write(c, b"C")\n'
    r, w = os.pipe()
    os.close(r)
    try:
        _, end = start(_bst(tmp_path, BST + waits), SAYS, stderr=w)
    finally:
        os.close(w)

    assert end() == (0, b"D", "")


# -- UX-2232: before bst's exec --------------------------------------------------------------------------------------

PAUSED = """
real = keeper._dies_with
def paused(me):
    def setup():
        with open(tmp + "/child.part", "w") as f:
            f.write(str(os.getpid()))
        os.rename(tmp + "/child.part", tmp + "/child")
        while not os.path.exists(tmp + "/go") and os.getppid() == me:
            time.sleep(0.01)
        real(me)()
    return setup
keeper._dies_with = paused
"""


@pytest.mark.parametrize("sig", [signal.SIGINT, signal.SIGQUIT, signal.SIGTERM], ids=lambda sig: sig.name)
def test_a_signal_to_the_child_before_its_exec_ends_with_a_byte(tmp_path, start, sig):
    """The child ends by the signal itself: nothing raises in it, and no byte on C says bst never ran."""
    _, end = start(_bst(tmp_path), PAUSED)
    _until(tmp_path / "child")
    os.kill(int((tmp_path / "child").read_text()), sig)
    (tmp_path / "go").touch()

    assert end() == (-sig, b"N", "")
    assert not (tmp_path / "up").exists()


RAISES = """
def raises(_me):
    def setup():
        raise KeyboardInterrupt
    return setup
keeper._dies_with = raises
"""


def test_a_child_that_raises_before_its_exec_is_bst_never_started(tmp_path, start):
    proc, end = start(_bst(tmp_path), RAISES, stderr=subprocess.PIPE)

    assert end() == (127, b"D", "")
    assert proc.stderr.read().decode().startswith("bga: keeper: bst did not start: SubprocessError: ")


def test_a_failed_spawn_writes_d_past_a_stderr_no_one_reads(tmp_path, start):
    """D comes first: the line about it waits on the pipe for as long as nobody reads."""
    r, w = os.pipe()
    os.set_blocking(w, False)
    with contextlib.suppress(BlockingIOError):
        while True:
            os.write(w, b"x")
    os.set_blocking(w, True)
    proc, end = start(["/nonexistent/bst"], stderr=w)
    os.close(w)
    try:
        assert end.ready(30), "no D while stderr was full"
        assert proc.poll() is None, "stderr was not full: the cell measured nothing"
        said = b"".join(iter(lambda: os.read(r, 65536), b""))
    finally:
        os.close(r)

    assert end() == (127, b"D", "") and b"bst did not start" in said


def test_bst_keeps_an_int_its_launcher_ignored(tmp_path, start):
    """`cmd &` in a non-interactive shell ignores INT; the keeper's own default must not undo it for bst."""
    before = signal.signal(signal.SIGINT, signal.SIG_IGN)
    try:
        _, end = start(["sh", "-c", f"grep SigIgn /proc/self/status > {tmp_path / 'ignored'}"])
    finally:
        signal.signal(signal.SIGINT, before)

    assert end()[0] == 0
    assert int((tmp_path / "ignored").read_text().split()[1], 16) & 1 << signal.SIGINT - 1
