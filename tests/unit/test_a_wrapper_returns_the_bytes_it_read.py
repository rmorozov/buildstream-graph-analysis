"""UX-1461: a wrapper gives the pool back the bytes it took, not one `+`
per token - GNU make may put any byte in the pipe and a client must
return what it read - including a trailing `\\n`, which `$(...)` strips.
The make 4.1/4.2 spelling `--jobserver-fds=R,W` is read wherever
`--jobserver-auth=` is. Real wrappers, real FIFO and pipe, dash and bash.
"""

import os
import pathlib
import shutil
import subprocess

import pytest

NO_SHELL = "this shell is not installed on the host"
SHELLS = [pytest.param(sh, marks=pytest.mark.skipif(not shutil.which(sh), reason=NO_SHELL)) for sh in ("dash", "bash")]

REPO = pathlib.Path(__file__).resolve().parents[2]
WRAPPERS = REPO / "tools/jobserver/client/wrappers"


def _tool(tmp_path, name):
    """Prints its argv and its MAKEFLAGS where the test can read them."""
    out = tmp_path / "seen"
    tool = tmp_path / "bin" / pathlib.PurePosixPath(name).name
    tool.parent.mkdir(exist_ok=True)
    tool.write_text(
        f'#!/bin/sh\ncase "$1" in --help|--version) exit 0 ;; esac\nprintf "%s\\n%s\\n" "$*" "$MAKEFLAGS" > "{out}"\n'
    )
    tool.chmod(0o755)
    return tool.parent, out


def _run(shell, tmp_path, name, makeflags, *, pass_fds=(), extra=None):
    bin_dir, out = _tool(tmp_path, name)
    env = {
        **os.environ,
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "MAKEFLAGS": makeflags,
        "BST_TRACE_WRAPPER_CAP": "3",
        "BGA_WRAPPER_ACQUIRE_MS": "2000",
        "LC_ALL": "C.UTF-8",
        **(extra or {}),
    }
    proc = subprocess.run(
        [shell, str(WRAPPERS / name)], env=env, pass_fds=pass_fds, capture_output=True, text=True, timeout=20
    )
    assert proc.returncode == 0, proc.stderr
    argv, flags = out.read_text().split("\n")[:2]
    return argv, flags


def _drain(fd):
    os.set_blocking(fd, False)
    got = b""
    while True:
        try:
            chunk = os.read(fd, 64)
        except BlockingIOError:
            return got
        if not chunk:
            return got
        got += chunk


@pytest.mark.parametrize("shell", SHELLS)
@pytest.mark.parametrize(
    "tokens",
    [b"+++", b"abc", b"a\xffz", b"\xc3\xa9+", b"ab\n", b"\n\n\n", b"\n+\n", b" a "],
    ids=["plus", "letters", "high-byte", "utf8-pair", "trailing-newline", "only-newlines", "newline-ends", "spaces"],
)
def test_the_bytes_taken_are_the_bytes_returned(tmp_path, shell, tokens):
    fifo = tmp_path / "jobserver"
    os.mkfifo(fifo)
    fd = os.open(fifo, os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, tokens)
    argv, _ = _run(shell, tmp_path, "ld.lld", f"-j4 --jobserver-auth=fifo:{fifo}")
    assert argv == "--threads=4 --thinlto-jobs=4", "three tokens held plus the implicit one, whatever their bytes"
    assert _drain(fd) == tokens, "the same bytes, in the same order, are back in the pool"
    os.close(fd)


@pytest.mark.parametrize("shell", SHELLS)
@pytest.mark.parametrize("flag", ["--jobserver-auth", "--jobserver-fds"])
def test_a_make_4_1_fd_pair_is_held_like_a_4_3_one(tmp_path, shell, flag):
    r, w = os.pipe()
    os.write(w, b"ab+")
    argv, _ = _run(shell, tmp_path, "ld.lld", f"-j4 {flag}={r},{w}", pass_fds=(r, w))
    assert argv == "--threads=4 --thinlto-jobs=4", f"{flag} names a pool this wrapper holds from"
    assert _drain(r) == b"ab+"
    os.close(r)
    os.close(w)


@pytest.mark.parametrize("shell", SHELLS)
def test_the_lto_shim_strips_a_make_4_1_auth_too(tmp_path, shell):
    r, w = os.pipe()
    argv, flags = _run(
        shell,
        tmp_path,
        "flto/gcc",
        f"-j4 --jobserver-fds={r},{w} -k",
        pass_fds=(r, w),
        extra={"BST_TRACE_FLTO_ACTIVE": "1"},
    )
    assert "jobserver" not in flags, flags
    assert "-k" in flags
    os.close(r)
    os.close(w)


@pytest.mark.parametrize("shell", SHELLS)
def test_an_empty_pool_runs_the_tool_on_its_implicit_token(tmp_path, shell):
    fifo = tmp_path / "jobserver"
    os.mkfifo(fifo)
    fd = os.open(fifo, os.O_RDWR | os.O_NONBLOCK)
    argv, _ = _run(shell, tmp_path, "ld.lld", f"-j4 --jobserver-auth=fifo:{fifo}")
    assert argv == "--threads=1 --thinlto-jobs=1"
    assert _drain(fd) == b"", "nothing was taken, so nothing is written back"
    os.close(fd)


@pytest.mark.parametrize("shell", SHELLS)
@pytest.mark.parametrize("order", [("--jobserver-fds", "--jobserver-auth"), ("--jobserver-auth", "--jobserver-fds")])
def test_the_last_of_two_auths_wins(tmp_path, shell, order):
    """Both spellings in one MAKEFLAGS: the wrapper holds from the last, as make does."""
    (r1, w1), (r2, w2) = os.pipe(), os.pipe()
    os.write(w1, b"aaa")
    os.write(w2, b"b")
    first, last = order
    argv, _ = _run(shell, tmp_path, "ld.lld", f"-j4 {first}={r1},{w1} {last}={r2},{w2}", pass_fds=(r1, w1, r2, w2))
    assert argv == "--threads=2 --thinlto-jobs=2", (
        "one token in the last pool, three in the first: width says which was read"
    )
    assert _drain(r2) == b"b", "the last auth's pool was held from and paid back"
    assert _drain(r1) == b"aaa", "the first auth's pool was never touched"
    for fd in (r1, w1, r2, w2):
        os.close(fd)
