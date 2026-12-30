"""UX-3960: a line of a wrapper or of the gate holds a build for 1 s at most a process, whatever stderr is full of.

A held tool is one still there at `HELD_S`; the tools behind the wrappers are stubs that write nothing to stderr."""

import os
import pathlib
import re
import shutil
import signal
import subprocess
import threading
import time

import pytest

from tests import jobserver_peak, token_fault
from tools.native_trace import prebuilt

pytestmark = pytest.mark.timeout(120)
HELD_S = 20
COMMON = jobserver_peak.WRAPPERS / "_common.sh"
KINDS = ("pipe", "socket", "terminal")
#: `{who says it: (argv, what it changes of the environment)}`; the first four are UX-3960's own.
CELLS = {
    "make, no helper": (["make", "-j8"], {"BGA_TOKEN": None}),
    "ld.lld, no helper": (["ld.lld"], {"BGA_TOKEN": None}),
    "make, no such sub-pool mode": (["make"], {"BST_TRACE_JOBSERVER_SUBPOOL": "nonsense"}),
    "make, past the relay's width": (["make", "-j1000000"], {}),
    "make, both and no helper": (
        ["make", "-j1000000"],
        {"BST_TRACE_JOBSERVER_SUBPOOL": "nonsense", "BGA_TOKEN": None},
    ),
}


@pytest.fixture(scope="module")
def gate(tmp_path_factory):
    out = tmp_path_factory.mktemp("jsgate") / "jsgate.so"
    subprocess.run(prebuilt.jsgate_argv(prebuilt.compiler()[0], str(out)), check=True, capture_output=True)
    return str(out)


@pytest.fixture
def pool(tmp_path):
    os.mkfifo(tmp_path / "vault")
    fd = os.open(tmp_path / "vault", os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, b"abc")
    yield fd
    os.close(fd)


def _ran(argv, env, kind, drain_after=None):
    """`(exit, seconds, stdout, what stderr's reader got)`; a held group is killed and its exit is None."""
    r, w = jobserver_peak.full(kind) if kind else os.pipe()
    os.set_blocking(r, False)
    said, began = b"", time.monotonic()
    proc = subprocess.Popen(argv, env=env, stdout=subprocess.PIPE, stderr=w, start_new_session=True)
    try:
        if drain_after is not None:
            time.sleep(drain_after)
            said = _drained(r)
        out = proc.communicate(timeout=HELD_S)[0].decode()
        code = proc.returncode
    except subprocess.TimeoutExpired:
        code, out = None, ""
    finally:
        took = time.monotonic() - began
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.communicate()
        assert os.get_blocking(w), "fd 2's flags are every other writer's"
        said += _drained(r)
        os.close(r)
        os.close(w)
    return code, took, out, said.decode().lstrip("x")


def _drained(r):
    got = b""
    try:
        while piece := os.read(r, 1 << 20):
            got += piece
    except BlockingIOError:
        pass
    return got


def _heard(argv, env, *how):
    """`_ran` for lines that stderr has room for: one is given up after a second, so a run that long is no reading (UX-4302)."""
    for _ in range(5):
        ran = _ran(argv, env, *how)
        if ran[0] is None or ran[1] < 0.9:
            break
    return ran


def _wrapped(tmp_path, cell):
    argv, change = CELLS[cell]
    real = tmp_path / "real"
    real.mkdir()
    (real / argv[0]).write_text("#!/bin/sh\necho ran\n")
    (real / argv[0]).chmod(0o755)
    env = jobserver_peak.clean_env([jobserver_peak.WRAPPERS, real])
    env.update(BGA_TOKEN=token_fault.build_helper(), MAKEFLAGS=f" --jobserver-auth=fifo:{tmp_path / 'vault'}")
    env.update(BST_TRACE_JSGATE="off", **{key: value for key, value in change.items() if value})
    if "BGA_TOKEN" in change:
        del env["BGA_TOKEN"]
    return [str(jobserver_peak.WRAPPERS / argv[0]), *argv[1:]], env


@pytest.mark.parametrize("cell", CELLS)
def test_no_line_of_a_wrapper_holds_its_tool(tmp_path, pool, cell):
    argv, env = _wrapped(tmp_path, cell)
    code, _, out, said = _heard(argv, env, None)
    assert (code, out) == (0, "ran\n") and said.startswith(f"bga: {pathlib.Path(argv[0]).name}: "), said
    code, _, out, said = _ran(argv, env, "pipe")
    assert (code, out, said) == (0, "ran\n", ""), "None is a tool still held"
    assert jobserver_peak.left(pool) == 3


@pytest.mark.parametrize("kind", KINDS)
def test_nor_does_any_kind_of_stderr(tmp_path, pool, kind):
    code, _, out, _ = _ran(*_wrapped(tmp_path, "make, no helper"), kind)
    assert (code, out) == (0, "ran\n")


def _shells():
    return [name for name in ("sh", "dash", "bash", "busybox") if shutil.which(name)]


def _say(shell, lines, patch=lambda text: text):
    text = COMMON.read_text()
    body = patch(text[text.index("\nbga_mute=\n") : text.index("# UX-846 (post-merge incident)")])
    script = f"set -eu\nbga_tool=t\n{body}\n" + "bga_say line\n" * lines + "wait; echo ran\n"
    return [shutil.which(shell), *(["sh"] if shell == "busybox" else []), "-c", script]


@pytest.mark.parametrize("shell", _shells())
def test_a_wrappers_lines_share_one_second_in_any_shell(shell):
    """And no sandbox needs a program for it: PATH is empty."""
    argv = _say(shell, 8)
    code, took, out, said = _ran(argv, {"PATH": "/nowhere"}, "pipe")
    assert (code, out, said) == (0, "ran\n", "") and 0.9 < took < 7, took
    code, _, out, said = _heard(argv, {"PATH": "/nowhere"}, None)
    assert (code, out, said) == (0, "ran\n", "bga: t: line\n" * 8), "in order, and nothing of the shell's own"
    code, _, out, said = _heard(argv, {"PATH": "/nowhere"}, "pipe", 0.2)
    assert (code, out, said) == (0, "ran\n", "bga: t: line\n" * 8), "a reader within the second"


@pytest.mark.parametrize("starts", [99.6, 999.5, 1008.0])
@pytest.mark.parametrize("shell", _shells())
def test_the_second_is_whole_when_the_uptime_gains_a_digit(tmp_path, shell, starts):
    """UX-4282: read as one number with a digit put before it, 999.99 to 1000.00 was 9,000 s."""
    uptime, over, began = tmp_path / "uptime", threading.Event(), time.monotonic()

    def write():
        (tmp_path / "next").write_text(f"{starts + time.monotonic() - began:.2f} 1.00\n")
        (tmp_path / "next").rename(uptime)

    def clock():
        while not over.wait(0.005):
            write()

    write()
    ticking = threading.Thread(target=clock)
    ticking.start()
    try:
        argv = _say(shell, 8, lambda text: text.replace("/proc/uptime", str(uptime)))
        code, took, out, _ = _ran(argv, {"PATH": "/nowhere"}, "pipe")
    finally:
        over.set()
        ticking.join()
    assert (code, out) == (0, "ran\n") and took > 0.9, took


def _of(session):
    """`{pid: its /proc status}` of the processes of a session that have not ended."""
    found = {}
    for at in pathlib.Path("/proc").glob("[0-9]*"):
        try:
            state = (at / "stat").read_text().rpartition(")")[2].split()
            if int(state[3]) == session and state[0] != "Z":
                found[int(at.name)] = dict(line.split(":", 1) for line in (at / "status").read_text().splitlines())
        except (OSError, IndexError):
            continue
    return found


@pytest.fixture
def held(request):
    """`start(argv, env, count)`: the command on a full stderr, once its session has `count` processes."""
    started = []

    def start(argv, env, count, kind="pipe"):
        ends = jobserver_peak.full(kind)
        proc = subprocess.Popen(
            argv, env=env, stdout=subprocess.PIPE, stderr=ends[1], start_new_session=True,
            preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL),
        )  # fmt: skip
        started.append((proc, ends))
        end = time.monotonic() + 10
        while len(_of(proc.pid)) < count and time.monotonic() < end:
            time.sleep(0.005)
        return proc

    yield start
    for proc, ends in started:
        for pid in _of(proc.pid):
            os.kill(pid, signal.SIGKILL)
        proc.communicate()
        for end in ends:
            os.close(end)


def _signalled(held, shell, send):
    """The wrapper after `send(pid)`, which reached it within its second: on a busy host a later one finds it gone (UX-4281)."""
    for _ in range(5):
        began = time.monotonic()
        proc = held(_say(shell, 1), {"PATH": "/nowhere"}, 3)
        send(proc.pid)
        took = time.monotonic() - began
        out = proc.communicate(timeout=HELD_S)[0]
        if took < 0.9:
            return proc, out
    pytest.fail(f"no signal of 5 was sent within the second, the last after {took:.1f} s")


@pytest.mark.parametrize("whole", [False, True], ids=["the shell alone", "its group"])
@pytest.mark.parametrize("shell", _shells())
def test_a_signal_within_the_second_ends_the_wrapper_and_leaves_no_process(held, shell, whole):
    """bash drops an INT whose child ended well, and a writer whose shell is dead would hold the pool's files for good."""
    for sig in (signal.SIGINT, signal.SIGTERM):
        proc, out = _signalled(held, shell, lambda pid, sig=sig: (os.killpg if whole else os.kill)(pid, sig))
        assert (out, proc.returncode) == (b"", -sig)
        assert _of(proc.pid) == {}


@pytest.mark.parametrize("shell", _shells())
def test_of_two_signals_a_ctrl_c_first_is_the_one_it_dies_of(held, shell):
    def both(pid):
        os.killpg(pid, signal.SIGINT)
        time.sleep(0.05)
        os.killpg(pid, signal.SIGTERM)

    assert _signalled(held, shell, both)[0].returncode == -signal.SIGINT


@pytest.mark.parametrize("shell", _shells())
def test_a_plain_file_costs_a_line_no_process(tmp_path, shell):
    """So a process limit that the build itself keeps to costs it nothing where stderr is a log."""
    argv = _say(shell, 2, lambda text: text.replace("    (\n", "    exit 9\n    (\n"))
    with open(tmp_path / "log", "wb") as log:
        assert subprocess.run(argv, env={"PATH": "/nowhere"}, stderr=log, stdout=subprocess.DEVNULL).returncode == 0
    assert (tmp_path / "log").read_text() == "bga: t: line\n" * 2


@pytest.mark.parametrize("shell", _shells())
@pytest.mark.parametrize("uptime", [None, "", "12", "soon"])
def test_a_sandbox_with_no_uptime_to_read_holds_no_tool(tmp_path, shell, uptime):
    """No file, or one that a sandbox made up: the count ends the wait."""
    if uptime is not None:
        (tmp_path / "uptime").write_text(f"{uptime}\n")
    argv = _say(shell, 1, lambda text: text.replace("/proc/uptime", str(tmp_path / "uptime")))
    assert _ran(argv, {"PATH": "/nowhere"}, "pipe")[::2] == (0, "ran\n")


def test_every_line_of_a_wrapper_goes_through_bga_say():
    for path in filter(pathlib.Path.is_file, jobserver_peak.WRAPPERS.rglob("*")):
        text = re.sub(r"(?m)^\s*#.*", "", path.read_text())
        plain = re.findall(r".*(?:>&\s*2|/dev/stderr|/proc/self/fd/2).*", text)
        ours = text[text.index("bga_say() {") : text.index("bga_within_a_second() {")] if path == COMMON else ""
        assert all(line in ours for line in plain) and len(plain) == (3 if ours else 0), (path.name, plain)


def _gated(tmp_path, gate, pool):
    (tmp_path / "Makefile").write_text("all: a b\na b: ; @echo ran\n")
    env = jobserver_peak.clean_env([])
    at = os.fstat(pool)
    env.update(LD_PRELOAD=gate, BGA_TOKEN="/bin/false", MAKEFLAGS=f" --jobserver-auth=fifo:{tmp_path / 'vault'}")
    env["BST_TRACE_JOBSERVER_POOL"] = f"{at.st_dev}:{at.st_ino}"  # so make's own width line is not said
    return ["make", "-C", str(tmp_path), "--no-print-directory", "-j4"], env


@pytest.mark.parametrize("kind", KINDS)
def test_no_line_of_the_gate_holds_its_make(tmp_path, pool, gate, kind):
    argv, env = _gated(tmp_path, gate, pool)
    code, _, out, said = _heard(argv, env, None)
    assert (code, out) == (0, "ran\nran\n") and "the gate cannot start" in said, said
    code, took, out, said = _ran(argv, env, kind)
    assert (code, out) == (0, "ran\nran\n") and "bga" not in said and took > 0.9, "None is a make still held"
    code, _, out, said = _ran(argv, env, kind, drain_after=0.2)
    assert (code, out) == (0, "ran\nran\n") and "the gate cannot start" in said, said
    assert jobserver_peak.left(pool) == 3


@pytest.mark.parametrize("flags", [[], ["-DWRITE_NOWAIT=0x40000000"]], ids=["now", "before Linux 6.5"])
def test_the_gates_lines_share_one_second(tmp_path, flags):
    source = COMMON.parents[1] / "jsgate.c"
    (tmp_path / "says.c").write_text(
        f'#include "{source}"\nint main(void) {{ resolve(); for (int i = 0; i < 8; i++) say("line\\n", 5); return 0; }}\n'
    )
    built = [*prebuilt.compiler()[0], "-w", *flags, "-o", str(tmp_path / "says"), str(tmp_path / "says.c"), "-ldl"]
    subprocess.run(built, check=True)
    assert _ran([str(tmp_path / "says")], {}, None)[::3] == (0, "line\n" * 8)
    code, took, _, said = _ran([str(tmp_path / "says")], {}, "pipe")
    assert (code, said) == (0, "") and 0.9 < took < 7, took


def test_the_gates_child_takes_no_signal_of_makes(tmp_path, pool, gate, held):
    """A copy of make that ran make's handler would delete its targets and say so a second time."""
    argv, env = _gated(tmp_path, gate, pool)
    proc = held(argv, env, 2, "terminal")
    time.sleep(0.2)  # the gate's relay came first, and is gone
    [child] = [status for pid, status in _of(proc.pid).items() if pid != proc.pid]
    blocked = int(child["SigBlk"], 16)
    assert all(blocked >> (sig - 1) & 1 for sig in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM, signal.SIGCHLD))
    assert proc.communicate(timeout=HELD_S)[0] == b"ran\nran\n"


def test_the_gate_writes_to_stderr_in_say_alone():
    text = re.sub(r"/\*[\s\S]*?\*/", "", (COMMON.parents[1] / "jsgate.c").read_text())
    ours = text[text.index("static ssize_t say_child(") : text.index("static int g_pairing;")]
    writes = r"\b\w*(?:write|send)\w*\(2,|SYS_p?write\w*, 2\w*,|\bperror\(|\bfprintf\("
    assert re.findall(writes, text) == re.findall(writes, ours) != []
