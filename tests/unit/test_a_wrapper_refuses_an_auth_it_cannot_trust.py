"""UX-1452: GNU make marks its jobserver fds close-on-exec for a recipe
line without `+`, but MAKEFLAGS still names them - so a wrapper meets
an auth whose fd is closed, or reused by an unrelated file. It now runs
the tool on its implicit token, as make itself does, and never fails the
build, writes into a file that is not a FIFO, or creates one.
"""

import array
import fcntl
import json
import os
import pathlib
import subprocess
import termios

import pytest

pytestmark = pytest.mark.usefixtures("pipes_let_go")

REPO = pathlib.Path(__file__).resolve().parents[2]
WRAPPERS = REPO / "tools/jobserver/client/wrappers"


def _readable(fd):
    buf = array.array("i", [0])
    fcntl.ioctl(fd, termios.FIONREAD, buf, True)
    return buf[0]


def _tool(tmp_path, name="ld.lld"):
    out = tmp_path / "argv"
    tool = tmp_path / "bin" / name
    tool.parent.mkdir(exist_ok=True)
    if not tool.exists():
        tool.write_text(f'#!/bin/sh\ncase "$1" in --help|--version) exit 0 ;; esac\nprintf "%s\\n" "$*" > "{out}"\n')
        tool.chmod(0o755)
    return tool.parent, out


def _run(tmp_path, auth, *, pass_fds=(), name="ld.lld", args=()):
    bin_dir, out = _tool(tmp_path, name)
    ledger = tmp_path / "ledger.jsonl"
    env = {
        **os.environ,
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "MAKEFLAGS": f"-j4 --jobserver-auth={auth}",
        "BST_TRACE_WRAPPER_CAP": "3",
        "BST_TRACE_JOBSERVER_LEDGER": str(ledger),
        "BGA_WRAPPER_ACQUIRE_MS": "2000",
    }
    proc = subprocess.run(
        ["sh", str(WRAPPERS / name), *args], env=env, pass_fds=pass_fds, capture_output=True, text=True, timeout=20
    )
    rows = [json.loads(line) for line in ledger.read_text().splitlines() if line.strip()] if ledger.exists() else []
    return proc, (out.read_text().strip() if out.exists() else None), rows


def _closed_fd():
    r, w = os.pipe()
    os.close(r)
    os.close(w)
    return r


class TestAnAuthTheWrapperCannotTrustRunsOnTheImplicitToken:
    @pytest.mark.parametrize(
        "auth",
        ["{closed},{closed}", "abc", "3", "-1,-1", "fifo:{missing}", "fifo:"],
        ids=["closed-fds", "not-a-number", "one-number", "negative", "fifo-missing", "fifo-empty"],
    )
    def test_the_build_passes_at_width_1_and_says_why(self, tmp_path, auth):
        auth = auth.format(closed=_closed_fd(), missing=tmp_path / "no" / "fifo")
        proc, argv, rows = _run(tmp_path, auth)
        assert proc.returncode == 0, proc.stderr
        assert argv == "--threads=1 --thinlto-jobs=1", "the implicit token alone"
        assert "jobserver unavailable" in proc.stderr
        assert [row["event"] for row in rows] == ["unavailable"]
        assert not (tmp_path / "no").exists(), "nothing created at the named path"

    @pytest.mark.parametrize("half", ["read", "write"])
    def test_a_pair_with_one_good_half_is_refused(self, tmp_path, half):
        r, w = os.pipe()
        os.write(w, b"+++")
        closed = _closed_fd()
        auth = f"{r},{closed}" if half == "read" else f"{closed},{w}"
        proc, argv, rows = _run(tmp_path, auth, pass_fds=(r, w))
        assert proc.returncode == 0, proc.stderr
        assert argv == "--threads=1 --thinlto-jobs=1"
        assert _readable(r) == 3, "no token left the pool through the good half"
        assert [row["event"] for row in rows] == ["unavailable"]

    def test_a_pair_of_two_unrelated_pipes_is_refused(self, tmp_path):
        """Both numbers open and both pipes, but not one pipe: tokens read from one would go home to the other."""
        ra, wa = os.pipe()
        rb, wb = os.pipe()
        os.write(wa, b"+++")
        proc, argv, rows = _run(tmp_path, f"{ra},{wb}", pass_fds=(ra, wb))
        assert proc.returncode == 0, proc.stderr
        assert argv == "--threads=1 --thinlto-jobs=1"
        assert (_readable(ra), _readable(rb)) == (3, 0), "no token moved from one pipe to the other"
        assert [row["event"] for row in rows] == ["unavailable"]

    def test_a_regular_file_on_the_named_fd_is_never_read_or_written(self, tmp_path):
        victim = tmp_path / "victim"
        victim.write_bytes(b"hello world")
        fd = os.open(victim, os.O_RDWR)
        proc, argv, _rows = _run(tmp_path, f"{fd},{fd}", pass_fds=(fd,))
        os.close(fd)
        assert proc.returncode == 0, proc.stderr
        assert victim.read_bytes() == b"hello world"
        assert argv == "--threads=1 --thinlto-jobs=1"

    def test_a_regular_file_named_as_the_fifo_is_left_alone(self, tmp_path):
        victim = tmp_path / "victim"
        victim.write_bytes(b"hello world")
        proc, argv, _rows = _run(tmp_path, f"fifo:{victim}")
        assert proc.returncode == 0, proc.stderr
        assert victim.read_bytes() == b"hello world"
        assert argv == "--threads=1 --thinlto-jobs=1"

    def test_the_isolate_wrapper_passes_a_closed_pair_through_unopened(self, tmp_path):
        closed = _closed_fd()
        proc, argv, _rows = _run(tmp_path, f"{closed},{closed}", name="ctest", args=("--test-dir", "b"))
        assert proc.returncode == 0, proc.stderr
        assert argv == "--test-dir b"

    def test_the_patched_ninja_opener_creates_nothing_at_a_missing_fifo(self, tmp_path):
        """ninja PR #1140's client is told by the string compiled into it."""
        bin_dir, out = _tool(tmp_path, "ninja")
        ninja = bin_dir / "ninja"
        ninja.write_text(ninja.read_text() + "# ignoring GNU make jobserver\n")
        missing = tmp_path / "no" / "fifo"
        proc, argv, _rows = _run(tmp_path, f"fifo:{missing}", name="ninja", args=("-C", "b"))
        assert proc.returncode == 0, proc.stderr
        assert argv == "-C b"
        assert not (tmp_path / "no").exists()


class TestATrustedAuthStillHoldsTokens:
    """The positive side: the checks must not refuse a real FIFO or pipe."""

    def test_a_pipe_pair_on_two_fds(self, tmp_path):
        r, w = os.pipe()
        os.write(w, b"+++")
        proc, argv, rows = _run(tmp_path, f"{r},{w}", pass_fds=(r, w))
        assert proc.returncode == 0, proc.stderr
        assert argv == "--threads=4 --thinlto-jobs=4"
        assert _readable(r) == 3
        assert [row["event"] for row in rows] == ["acquire", "release"]

    def test_a_fifo_path(self, tmp_path):
        fifo = tmp_path / "jobserver"
        os.mkfifo(fifo)
        fd = os.open(fifo, os.O_RDWR | os.O_NONBLOCK)
        os.write(fd, b"++")
        proc, argv, _rows = _run(tmp_path, f"fifo:{fifo}")
        assert proc.returncode == 0, proc.stderr
        assert argv == "--threads=3 --thinlto-jobs=3"
        assert _readable(fd) == 2

    def test_the_last_auth_in_makeflags_wins(self, tmp_path):
        """make appends; a sub-make's auth follows its parent's."""
        r, w = os.pipe()
        os.write(w, b"+")
        closed = _closed_fd()
        bin_dir, out = _tool(tmp_path)
        env = {
            **os.environ,
            "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            "MAKEFLAGS": f"--jobserver-auth={closed},{closed} --jobserver-auth={r},{w}",
            "BST_TRACE_WRAPPER_CAP": "3",
            "BGA_WRAPPER_ACQUIRE_MS": "2000",
        }
        proc = subprocess.run(
            ["sh", str(WRAPPERS / "ld.lld")], env=env, pass_fds=(r, w), capture_output=True, text=True, timeout=20
        )
        assert proc.returncode == 0, proc.stderr
        assert out.read_text().strip() == "--threads=2 --thinlto-jobs=2"
        assert _readable(r) == 1
