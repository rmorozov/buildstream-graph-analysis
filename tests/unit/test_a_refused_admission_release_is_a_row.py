"""UX-1462 review 3: `run_admitted` gives its admission token back with one write; a write the
pool refuses is a ledger row and a stderr line, never a token lost in silence. A real FIFO and a
real fork, in a subprocess of its own (`run_admitted` forks).
"""

import json
import os
import pathlib
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]

_RUN = """
import errno, sys
sys.path.insert(0, {repo!r})
from tools.native_trace import bwrap_shim
real = bwrap_shim.os.write
def write(fd, data):
    if bytes(data) == b"+":
        raise OSError(errno.EIO, "refused")
    return real(fd, data)
bwrap_shim.os.write = write
sys.exit(bwrap_shim.run_admitted(sys.argv[1], [sys.argv[1]], (None, None), (sys.argv[2], None),
                                 (sys.argv[3], "a.bst")))
"""


def test_a_refused_admission_release_is_a_row(tmp_path):
    pool_path, ledger = tmp_path / "admission", tmp_path / "ledger.jsonl"
    os.mkfifo(pool_path)
    seed = os.open(pool_path, os.O_RDWR)
    os.write(seed, b"+")
    bwrap = tmp_path / "bwrap"
    bwrap.write_text("#!/bin/sh\nexit 0\n")
    bwrap.chmod(0o755)
    runner = tmp_path / "run.py"
    runner.write_text(_RUN.format(repo=str(REPO)))
    argv = [sys.executable, str(runner), str(bwrap), str(pool_path), str(ledger)]
    proc = subprocess.run(argv, capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, "the sandbox ran: a refused give-back does not fail the build"
    rows = [json.loads(line) for line in ledger.read_text().splitlines() if line.strip()]
    refused = [row for row in rows if row["event"] == "admission_release_refused"]
    assert [(row["element"], row["tokens"]) for row in refused] == [("a.bst", 1)], rows
    assert "refused" in refused[0]["error"]
    assert "admission token" in proc.stderr
    os.close(seed)
