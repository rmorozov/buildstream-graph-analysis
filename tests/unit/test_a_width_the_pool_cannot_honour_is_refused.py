"""UX-1465: a width the pool cannot honour is refused, not run.
`--jobserver 0` and `-1` reached the bwrap step as if they were widths,
and a `BST_TRACE_WRAPPER_CAP` of `abc`, `0` or `-1` made the wrapper's
`dd bs=` fail so it held nothing. `--jobserver` exits 2 on a non-positive
or non-numeric value (`off`, `auto` and N >= 1 still pass); a bad cap
falls back to the default (`nproc`). The wrapper runs for real under dash
and bash against a real FIFO; the CLI is a subprocess of `bga capture run`.
"""

import json
import os
import pathlib
import shutil
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
WRAPPERS = REPO / "tools/jobserver/client/wrappers"
SHELLS = [
    pytest.param(sh, marks=pytest.mark.skipif(not shutil.which(sh), reason="this shell is not installed on the host"))
    for sh in ("dash", "bash")
]


def _capture(tmp_path, value):
    argv = [
        sys.executable,
        "-m",
        "bga.cli",
        "capture",
        "run",
        f"--jobserver={value}",
        str(tmp_path),
        str(tmp_path / "o.json"),
    ]
    return subprocess.run(
        [*argv, "--", "bst", "build", "x.bst"],
        capture_output=True,
        text=True,
        timeout=60,
        cwd=REPO,
        env={**os.environ, "PYTHONPATH": str(REPO), "PATH": "/nonexistent-bin:/usr/bin:/bin"},
    )


@pytest.mark.parametrize("value", ["0", "-1", "-3", "abc", "2.5", ""])
def test_a_width_the_pool_cannot_honour_exits_2_naming_the_flag(tmp_path, value):
    done = _capture(tmp_path, value)
    assert done.returncode == 2, done.stderr[-400:]
    assert "argument --jobserver" in done.stderr


@pytest.mark.parametrize("value", ["off", "auto", "1", "4"])
def test_off_auto_and_a_positive_width_still_parse(value):
    from bga.cli import _translate_capture_jobserver
    from tools.bst_native_build_tracer import _jobserver_width

    argv = ["capture", "run", f"--jobserver={value}", "proj", "out.json", "--", "bst", "build", "x.bst"]
    out = _translate_capture_jobserver(argv)
    if value == "off":
        assert not [t for t in out if t.startswith("--jobserver")]
    else:
        token = next(t for t in out if t.startswith("--jobserver="))
        assert _jobserver_width(token.split("=", 1)[1]) >= 1
    assert out[:2] == ["capture", "run"]


@pytest.mark.parametrize("value", ["off", "auto", "4"])
def test_an_accepted_width_gets_past_the_usage_parse(tmp_path, value):
    done = _capture(tmp_path, value)
    assert "argument --jobserver" not in done.stderr and "usage:" not in done.stderr, done.stderr[-400:]


def test_the_snapshot_parser_refuses_zero_too():
    import argparse

    from tools.bga_snapshot import _jobserver_value

    for text in ("0", "-1", "abc"):
        with pytest.raises(argparse.ArgumentTypeError):
            _jobserver_value(text)
    assert [_jobserver_value(t) for t in ("off", "auto", "3")] == ["off", "auto", "3"]


def _acquired(tmp_path, shell, cap):
    cores = int(subprocess.run(["nproc"], capture_output=True, text=True).stdout)
    fifo = tmp_path / "jobserver"
    os.mkfifo(fifo)
    fd = os.open(fifo, os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, b"+" * (cores + 3))
    tool = tmp_path / "bin" / "ld.lld"
    tool.parent.mkdir()
    tool.write_text("#!/bin/sh\nexit 0\n")
    tool.chmod(0o755)
    ledger = tmp_path / "ledger.jsonl"
    env = {
        **os.environ,
        "PATH": f"{tool.parent}{os.pathsep}{os.environ['PATH']}",
        "MAKEFLAGS": f"--jobserver-auth=fifo:{fifo}",
        "BST_TRACE_JOBSERVER_LEDGER": str(ledger),
        "BGA_WRAPPER_ACQUIRE_MS": "2000",
        "BST_TRACE_WRAPPER_CAP": cap,
    }
    subprocess.run([shell, str(WRAPPERS / "ld.lld")], env=env, timeout=30, check=True)
    os.close(fd)
    rows = [json.loads(line) for line in ledger.read_text().splitlines() if line.strip()]
    return cores, next(r["tokens"] for r in rows if r["event"] == "acquire")


@pytest.mark.parametrize("shell", SHELLS)
@pytest.mark.parametrize(
    "cap", ["abc", "0", "000", "-1", "2.5", "", "1e3", "99999999999999999999", "9223372036854775808", "1000000"]
)
def test_a_bad_wrapper_cap_falls_back_to_the_default(tmp_path, shell, cap):
    cores, tokens = _acquired(tmp_path, shell, cap)
    assert tokens == cores, f"cap {cap!r}: took {tokens}, the default is nproc={cores}"


@pytest.mark.parametrize("shell", SHELLS)
def test_a_good_wrapper_cap_is_honoured(tmp_path, shell):
    _, tokens = _acquired(tmp_path, shell, "2")
    assert tokens == 2
