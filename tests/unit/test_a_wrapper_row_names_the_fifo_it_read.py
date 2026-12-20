"""UX-1721: `bga-token`'s `acquire` and `release` rows name the FIFO its vault read, `dev:ino`, as the broker's
`_fd_identity` reads a proxy - what places an untagged hold with the sandbox whose exit refund paid it. Through a
bound path or inherited fds, and inside a real `bwrap` sandbox where this host has one."""

import json
import os
import shutil
import subprocess

import pytest
import token_fault

from tools.jobserver import _io

pytestmark = pytest.mark.bst_job

BWRAP = ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp", "--unshare-pid"]
BWRAP += ["--unshare-user", "--die-with-parent"]


def _bwrap_runs():
    return shutil.which("bwrap") is not None and subprocess.run([*BWRAP, "true"], capture_output=True).returncode == 0


def _rows(ledger):
    return [json.loads(line) for line in ledger.read_text().splitlines() if line.strip()]


@pytest.mark.parametrize("sandboxed", [False, True], ids=["host", "bwrap"])
@pytest.mark.parametrize("auth", ["fifo", "fds"])
def test_each_row_names_the_fifo_the_broker_reads(tmp_path, auth, sandboxed):
    if sandboxed and not _bwrap_runs():
        pytest.skip("this host has no bwrap that runs")
    helper = token_fault.build_helper()
    if helper is None:
        pytest.fail("this tree's token.c did not build")
    (tmp_path / "px").mkdir()
    fifo = tmp_path / "px" / "a.bst.fifo"
    os.mkfifo(fifo)
    proxy = os.open(fifo, os.O_RDWR | os.O_NONBLOCK)
    os.write(proxy, b"++")
    root, argv, fds = str(tmp_path), [], ()
    if sandboxed:  # the scratch dir bound where the sandbox sees it, the helper beside it
        root, argv = "/tmp/sbx", [*BWRAP, "--bind", str(tmp_path), "/tmp/sbx", "--ro-bind", helper, "/tmp/bga-token"]
    if auth == "fds":
        fds = (os.open(fifo, os.O_RDONLY | os.O_NONBLOCK), os.open(fifo, os.O_WRONLY | os.O_NONBLOCK))
    word = f"fifo:{root}/px/a.bst.fifo" if auth == "fifo" else "{},{}".format(*fds)
    env = {"PATH": os.environ["PATH"], "MAKEFLAGS": f"-j3 --jobserver-auth={word}"}
    env["BST_TRACE_JOBSERVER_LEDGER"] = f"{root}/ledger.jsonl"
    run = ["/tmp/bga-token" if sandboxed else helper, "run", "--tool", "ninja", "--cap", "2", "--budget-ms", "1000"]
    try:
        subprocess.run([*argv, *run, "--", "true"], env=env, pass_fds=fds, timeout=30, check=True)
        dev, ino = _io._fd_identity(proxy)
    finally:
        for fd in (proxy, *fds):
            os.close(fd)
    rows = _rows(tmp_path / "ledger.jsonl")
    assert [(row["event"], row["tokens"]) for row in rows] == [("acquire", 2), ("release", 2)]
    assert [row["fifo"] for row in rows] == [f"{dev}:{ino}"] * 2
