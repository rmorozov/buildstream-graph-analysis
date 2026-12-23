"""UX-3061: ninja's `jobserver_pool.py` runs its command on our pool, and every call it cannot stand in for itself."""

import fcntl
import json
import os
import subprocess
import sys
import termios
import time

import pytest

from tests import jobserver_peak, token_fault

WRAPPER = jobserver_peak.WRAPPERS / "jobserver_pool.py"
#: Prints who ran, its argv and its MAKEFLAGS, and exits 3.
TELL = """#!{py}
import json, os, sys
print(json.dumps([{who!r}, sys.argv[1:], os.environ.get("MAKEFLAGS")]))
sys.exit(3)
"""
COMMAND = ["tool", "-v", "-C", "a b", ""]
JOINS = [
    [],
    ["-j4"],
    ["-j", "4"],
    ["--jobs=4"],
    ["--jobs", "16"],
    ["--fifo=/x y"],
    ["--fifo", "p", "-j4"],
    ["--pipe", "--no-check", "-j2"],
]
STANDS_ASIDE = [["-j", "1"], ["-j", "x"]] + [
    [word]
    for word in [
        "-j0",
        "-j1",
        "--jobs=1",
        "-j4x",
        "-j=4",
        "-j-1",
        "-j01",
        "--jobs=",
        "--job=4",
        "--help-usage",
        "-h",
        "--",
        "--unknown",
    ]
]
NO_POOL = [None, "-k", "--jobserver-auth=fifo:/nowhere", "--jobserver-auth=71,72", "-- X=--jobserver-auth=3,4"]


@pytest.fixture
def stage(tmp_path):
    (tmp_path / "bin").mkdir()
    for name, who in (("jobserver_pool.py", "script"), ("tool", "command")):
        path = tmp_path / "bin" / name
        path.write_text(TELL.format(py=sys.executable, who=who))
        path.chmod(0o755)
    os.mkfifo(tmp_path / "pool")
    return tmp_path


def _run(stage, args, auth, shell=()):
    env = jobserver_peak.clean_env([jobserver_peak.WRAPPERS, stage / "bin"])
    if auth:
        env["MAKEFLAGS"] = auth
    argv = [*shell, str(WRAPPER), *args]
    done = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=30, cwd=stage)
    assert done.stdout, done.stderr
    assert done.returncode == 3, "the exit status is the program's"
    return json.loads(done.stdout)


def _pool(stage):
    return f"--jobserver-auth=fifo:{stage / 'pool'}"


@pytest.mark.parametrize("shell", [(), ("bash",), (sys.executable,)], ids=["exec", "bash", "python"])
@pytest.mark.parametrize("options", JOINS, ids=" ".join)
def test_the_command_runs_in_the_scripts_place(stage, options, shell):
    auth = " -j9 " + _pool(stage)
    assert _run(stage, [*options, *COMMAND], auth, shell) == ["command", COMMAND[1:], auth]


@pytest.mark.parametrize("options", STANDS_ASIDE, ids=" ".join)
def test_the_script_itself_runs(stage, options):
    args = [*options, *COMMAND]
    assert _run(stage, args, _pool(stage))[:2] == ["script", args]


@pytest.mark.parametrize(
    "jobs,who", [("8", "script"), ("4", "command"), ("2", "command"), (" 8\n", "script"), ("", "script")]
)
def test_a_count_below_the_elements_jobs_is_the_recipes_cap(stage, monkeypatch, jobs, who):
    monkeypatch.setenv("JOBS", jobs)
    assert _run(stage, ["-j4", *COMMAND], _pool(stage))[0] == who
    assert _run(stage, COMMAND, _pool(stage))[0] == "command", "with no count there is no cap to keep"


def test_a_sandbox_without_the_script_runs_the_command(stage):
    (stage / "bin" / "jobserver_pool.py").unlink()
    assert _run(stage, ["-j4", *COMMAND], _pool(stage))[0] == "command"
    env = jobserver_peak.clean_env([jobserver_peak.WRAPPERS, stage / "bin"])
    done = subprocess.run([str(WRAPPER), "-j4", *COMMAND], env=env, capture_output=True, text=True, timeout=30)
    assert (done.returncode, "no real tool found" in done.stderr) == (127, True)


def test_the_script_under_itself_is_no_reentry(stage):
    args = ["--fifo", "a", "-j4", "jobserver_pool.py", "--fifo", "b", "-j4", *COMMAND]
    assert _run(stage, args, _pool(stage))[0] == "command"


@pytest.mark.parametrize("args", [[], ["-j4"], ["-j"], ["--fifo"]], ids=" ".join)
def test_no_command_is_the_scripts_to_refuse(stage, args):
    assert _run(stage, args, _pool(stage))[:2] == ["script", args]


@pytest.mark.parametrize("auth", NO_POOL)
def test_without_a_pool_to_join_the_script_makes_its_own(stage, auth):
    args = ["-j4", *COMMAND]
    assert _run(stage, args, auth) == ["script", args, auth]


@pytest.mark.parametrize("style", ["fifo", "pipe"])
def test_one_pool_holds_and_every_token_returns(tmp_path, style):
    """Eight jobs of a real ninja under a script asked for 8, on a pool of 2; make counts its tokens home. A pair is
    not ninja 1.13's to read: with no token helper it runs one job at a time."""
    log, bin_dir = tmp_path / "log", tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "jobserver_pool.py").write_text("#!/bin/sh\necho the script ran >&2\nexit 9\n")
    (bin_dir / "jobserver_pool.py").chmod(0o755)
    jobserver_peak.ninja_jobs(tmp_path, log)
    ninja_dir = jobserver_peak.client("ninja").rpartition("/")[0]
    env = jobserver_peak.clean_env([jobserver_peak.WRAPPERS, bin_dir, ninja_dir])
    env.pop("BGA_TOKEN", None)
    top, _widths, left = jobserver_peak.under_make(tmp_path, "jobserver_pool.py -j8 ninja -C .", 2, env, log, style)
    assert (top, left) == ({"fifo": 2, "pipe": 1}[style], 0)


@pytest.mark.parametrize("options,jobs", [(["-j3"], None), ([], "3"), ([], None)], ids=["count", "JOBS", "neither"])
def test_a_make_gets_the_width_its_own_wrapper_relays(stage, monkeypatch, options, jobs):
    if jobs:
        monkeypatch.setenv("JOBS", jobs)
    (stage / "bin" / "make").write_text((stage / "bin" / "tool").read_text())
    (stage / "bin" / "make").chmod(0o755)
    monkeypatch.setenv("BST_TRACE_JOBSERVER_SUBPOOL", "off")  # the make wrapper then execs the argv as it came
    width = ["-j3"] if options or jobs else []
    assert _run(stage, [*options, "make", "-k", "all"], _pool(stage))[:2] == ["command", [*width, "-k", "all"]]


def test_an_interrupted_make_leaves_the_pool_whole(tmp_path):
    """The recipe carries on: the tokens a stopped make held are the relay's to give back, as the script's own pool
    was its own to lose."""
    helper = token_fault.build_helper()
    if helper is None:
        pytest.skip("no compiler for the token helper")
    os.mkfifo(tmp_path / "pool")
    pool = os.open(tmp_path / "pool", os.O_RDWR | os.O_NONBLOCK)
    try:
        os.write(pool, b"+++")
        names = " ".join(f"t{i}" for i in range(8))
        (tmp_path / "Makefile").write_text(f"all: {names}\n{names}: ; @echo $@ >> began; sleep 2\n")
        make_dir = jobserver_peak.client("make").rpartition("/")[0]
        env = jobserver_peak.clean_env([jobserver_peak.WRAPPERS, make_dir])
        env |= {"BGA_TOKEN": helper, "MAKEFLAGS": _pool(tmp_path)}
        with subprocess.Popen([str(WRAPPER), "-j4", "make"], cwd=tmp_path, env=env, start_new_session=True) as proc:
            began = tmp_path / "began"
            _until(lambda: began.exists() and len(began.read_text().split()) == 4)
            proc.terminate()
            proc.wait(20)
        _until(lambda: _free(pool) == 3)
    finally:
        os.close(pool)


def _free(fd):
    size = bytearray(4)
    fcntl.ioctl(fd, termios.FIONREAD, size)
    return int.from_bytes(size, sys.byteorder)


def _until(holds, seconds=20):
    deadline = time.monotonic() + seconds
    while not holds():
        assert time.monotonic() < deadline, "never held"
        time.sleep(0.02)
