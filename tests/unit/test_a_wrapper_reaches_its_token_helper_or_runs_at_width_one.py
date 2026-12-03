"""UX-1512: a wrapper reaches `$BGA_TOKEN` and its grant child, or runs its tool at width 1.

A `BGA_TOKEN` that is unset, a plain file without +x, or a directory is `unavailable` at width 1 and
leaves the pool alone; a wrapper without +x, run as `dash W/ld.lld` or `bash W/ld.lld`, still holds
the pool through the helper. Real wrapper copy, real FIFO, a fake `ld.lld` that writes its argv down.
"""

import json
import os
import pathlib
import resource
import shutil
import signal
import subprocess

import pytest
import token_fault

NO_SHELL = "this shell is not installed on the host"
SHELLS = [pytest.param(sh, marks=pytest.mark.skipif(not shutil.which(sh), reason=NO_SHELL)) for sh in ("dash", "bash")]

REPO = pathlib.Path(__file__).resolve().parents[2]
WRAPPERS = REPO / "tools/jobserver/client/wrappers"
POOL = b"abc"


def _run(tmp_path, shell, token, executable=True, fsize=None):
    wrappers = tmp_path / "W"
    shutil.copytree(WRAPPERS, wrappers)
    if not executable:
        (wrappers / "ld.lld").chmod(0o644)
    real, argv = tmp_path / "bin" / "ld.lld", tmp_path / "argv"
    real.parent.mkdir()
    sigign = tmp_path / "sigign"
    status = f'while read -r k v; do [ "$k" = SigIgn: ] && printf "%s\\n" "$v" > "{sigign}"; done'
    real.write_text(
        f'#!/bin/sh\ncase "$1" in --help) exit 0 ;; esac\nprintf "%s\\n" "$*" > "{argv}"\n{status} < /proc/self/status\n:\n'
    )
    real.chmod(0o755)
    fifo, ledger = tmp_path / "jobserver", tmp_path / "ledger.jsonl"
    os.mkfifo(fifo)
    fd = os.open(fifo, os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, POOL)
    env = {
        "PATH": f"{wrappers}{os.pathsep}{real.parent}{os.pathsep}{os.environ['PATH']}",
        "MAKEFLAGS": f"--jobserver-auth=fifo:{fifo}",
        "BST_TRACE_WRAPPER_CAP": str(len(POOL)),
        "BST_TRACE_JOBSERVER_LEDGER": str(ledger),
    }
    if token is not None:
        env["BGA_TOKEN"] = str(token)
    if fsize is not None:  # the ledger past RLIMIT_FSIZE, the tool's own files under it
        ledger.write_bytes(b'{"event":"before"}\n' * 4)

    def limited():
        if fsize is not None:
            resource.setrlimit(resource.RLIMIT_FSIZE, (fsize, resource.RLIM_INFINITY))

    argv_ = [shell, str(wrappers / "ld.lld"), "in.o"]
    proc = subprocess.run(argv_, env=env, capture_output=True, timeout=60, preexec_fn=limited)
    try:
        vault = os.read(fd, 16)
    except BlockingIOError:
        vault = b""
    os.close(fd)
    rows = (
        [json.loads(line)["event"] for line in ledger.read_text().splitlines() if line.strip()]
        if ledger.exists()
        else []
    )
    tool = argv.read_text().split() if argv.exists() else None
    return proc, sorted(vault), rows, tool


@pytest.fixture(scope="module")
def helper():
    path = token_fault.build_helper()
    if path is None:
        pytest.fail("this tree's token.c did not build")
    return path


@pytest.mark.parametrize("shell", SHELLS)
@pytest.mark.parametrize("executable", [True, False], ids=["plus-x", "no-x"])
def test_a_wrapper_run_by_its_shell_holds_the_pool_through_the_helper(tmp_path, helper, shell, executable):
    proc, vault, rows, tool = _run(tmp_path, shell, helper, executable)
    assert proc.returncode == 0, proc.stderr.decode()
    assert tool[:2] == ["in.o", f"--threads={len(POOL) + 1}"], (tool, proc.stderr.decode())
    assert rows == ["acquire", "release"] and vault == sorted(POOL), (rows, vault)


@pytest.mark.parametrize("shell", SHELLS)
@pytest.mark.parametrize("kind", ["unset", "not-executable", "directory"])
def test_a_helper_that_is_not_an_executable_file_is_unavailable_at_width_one(tmp_path, shell, kind):
    plain = tmp_path / "bga-token"
    plain.write_text("#!/bin/sh\nexit 99\n")
    token = {"unset": None, "not-executable": plain, "directory": tmp_path}[kind]
    proc, vault, rows, tool = _run(tmp_path, shell, token)
    assert proc.returncode == 0, proc.stderr.decode()
    assert tool[:2] == ["in.o", "--threads=1"] and rows == ["unavailable"], (tool, rows, proc.stderr.decode())
    assert vault == sorted(POOL), "the pool is not touched"


@pytest.mark.parametrize("shell", SHELLS)
def test_a_ledger_past_the_file_size_limit_costs_the_row_never_the_tool(tmp_path, shell):
    """The third review's LOW: `bga_ledger` past RLIMIT_FSIZE killed the wrapper with SIGXFSZ (rc 153, the tool
    never ran). The row is refused; the tool runs at width one, with SIGXFSZ at its default, not ignored."""
    proc, vault, rows, tool = _run(tmp_path, shell, None, fsize=64)
    assert proc.returncode == 0, (proc.returncode, proc.stderr.decode())
    assert tool[:2] == ["in.o", "--threads=1"] and rows == ["before"] * 4 and vault == sorted(POOL), (tool, rows)
    ignored = int((tmp_path / "sigign").read_text(), 16)
    assert not ignored & (1 << (signal.SIGXFSZ - 1)), f"the tool inherited SIGXFSZ ignored: SigIgn {ignored:#x}"
