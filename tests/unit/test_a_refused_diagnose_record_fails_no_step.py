"""UX-3161: under `--diagnose` a step ends as it does without it, whatever becomes of the copy of its stderr."""

import fcntl
import os
import resource
import subprocess
import sys
import time

import pytest

from tests.jobserver_peak import REPO
from tools.native_trace import bwrap_shim

RUN = (
    "import sys; sys.path.insert(0, sys.argv[1]); from tools.native_trace import bwrap_shim as b;"
    "sys.exit(b._exec_or_run(sys.argv[3], [sys.argv[3]], sys.argv[2], None))"
)
LINES = 300
STEP = f"#!/bin/sh\ni=0; while [ $i -lt {LINES} ]; do printf '%063d\\n' $i >&2; i=$((i+1)); done; echo done\n"
WHOLE = "".join(f"{i:063d}\n" for i in range(LINES))


@pytest.fixture
def step(tmp_path):
    fake = tmp_path / "bwrap"
    fake.write_text(STEP)
    fake.chmod(0o755)
    return str(fake)


def _argv(step, record):
    return [sys.executable, "-c", RUN, str(REPO), str(record), step]


def _limit():
    resource.setrlimit(resource.RLIMIT_FSIZE, (8192, resource.RLIM_INFINITY))


def test_a_record_cut_in_mid_run_leaves_the_step_whole(tmp_path, step):
    record = tmp_path / "record"
    done = subprocess.run(_argv(step, record), capture_output=True, text=True, timeout=60, preexec_fn=_limit)
    assert (done.returncode, done.stdout, done.stderr) == (0, "done\n", WHOLE)
    kept = record.read_text()
    assert kept and WHOLE.startswith(kept), "what is kept is a prefix"


def test_a_record_refused_at_open_or_at_its_first_write_leaves_the_step_whole(tmp_path, step):
    (tmp_path / "dir").mkdir()
    os.symlink("/dev/full", tmp_path / "full")
    for record in (tmp_path / "dir", tmp_path / "full", tmp_path / "gone/record"):
        done = subprocess.run(_argv(step, record), capture_output=True, text=True, timeout=60)
        assert (done.returncode, done.stdout, done.stderr) == (0, "done\n", WHOLE), record


def test_a_first_write_refused_drops_the_record(tmp_path, step):
    zero = lambda: resource.setrlimit(resource.RLIMIT_FSIZE, (0, resource.RLIM_INFINITY))
    done = subprocess.run(_argv(step, tmp_path / "r"), capture_output=True, text=True, timeout=60, preexec_fn=zero)
    assert (done.returncode, done.stderr, (tmp_path / "r").read_text()) == (0, WHOLE, "")


@pytest.fixture
def long(step):
    """Past the 64 KiB a pipe holds, so the step is still writing when its reader is found gone."""
    with open(step, "w") as text:
        text.write(STEP.replace(str(LINES), "6000"))
    return step


def test_a_stderr_with_no_reader_ends_the_step_as_without_diagnose(tmp_path, long):
    codes = []
    for argv in ([long], _argv(long, tmp_path / "record")):
        read, write = os.pipe()
        os.close(read)
        parent = ["sh", "-c", '"$@"; exit $?', "sh"]  # one that leaves SIGPIPE at its default: the shim reads it there
        codes.append(subprocess.run([*parent, *argv], stdout=subprocess.PIPE, stderr=write, timeout=60).returncode)
        os.close(write)
    assert codes[0] == codes[1] != 0


@pytest.mark.parametrize("stderr", ["full", "closed", "both"])
def test_a_stderr_that_refuses_costs_the_step_nothing_more(tmp_path, long, stderr):
    redirect = {"full": "2>/dev/full", "closed": "2>&-", "both": "1>&- 2>&-"}[stderr]
    argv = ["sh", "-c", f'"$@" {redirect}', "sh", *_argv(long, tmp_path / "record")]
    done = subprocess.run(argv, capture_output=True, text=True, timeout=60)
    alone = subprocess.run(["sh", "-c", f'"$@" {redirect}', "sh", long], capture_output=True, text=True, timeout=60)
    assert (done.returncode, done.stdout) == (alone.returncode, alone.stdout)


@pytest.mark.parametrize("closed", ["2>&-", "0<&- 1>&- 2>&-"])
def test_a_step_that_fails_on_its_closed_stderr_still_fails(tmp_path, step, closed):
    with open(step, "w") as text:
        text.write("#!/bin/sh\necho hi >&2 && exit 0\nexit 9\n")
    argv = ["sh", "-c", f'"$@" {closed}', "sh", *_argv(step, tmp_path / "record")]
    assert subprocess.run(argv, capture_output=True, timeout=60).returncode == 9


def test_a_full_non_blocking_stderr_is_waited_for(tmp_path, step):
    read, write = os.pipe()
    os.set_blocking(write, False)
    fcntl.fcntl(write, fcntl.F_SETPIPE_SZ, 4096)
    proc = subprocess.Popen(_argv(step, tmp_path / "record"), stdout=subprocess.PIPE, stderr=write)
    os.close(write)
    time.sleep(1)  # the pipe fills
    with os.fdopen(read, "rb") as reader:
        said = reader.read().decode()
    out, _ = proc.communicate(timeout=60)
    assert (proc.returncode, out, said) == (0, b"done\n", WHOLE)


@pytest.mark.parametrize("fork", ["_exec_or_run(sys.argv[3], [sys.argv[3]], sys.argv[2], None)",
                                  "_exec_or_run(sys.argv[3], [sys.argv[3]], None, sys.argv[2])"], ids=["tee", "plan"])  # fmt: skip
def test_an_ignored_sigchld_runs_the_step_once_and_reaches_it(tmp_path, step, fork):
    ignoring = "import os,signal,sys; signal.signal(17, signal.SIG_IGN); os.execv(sys.argv[1], sys.argv[1:])"
    with open(step, "w") as text:  # not `sh`, which sets SIGCHLD itself
        text.write(f"#!{sys.executable}\nimport signal, sys\nprint(signal.getsignal(17))\nsys.exit(3)\n")
    shim = [
        sys.executable,
        "-c",
        RUN[: RUN.index("sys.exit(")] + f"sys.exit(b.{fork})",
        str(REPO),
        str(tmp_path / "r"),
        step,
    ]
    seen = [
        subprocess.run([sys.executable, "-c", ignoring, *argv], capture_output=True, text=True, timeout=60)
        for argv in ([step], shim)
    ]
    assert (seen[1].returncode, seen[1].stdout) == (3, seen[0].stdout)


def test_a_short_write_ends_the_record():
    read, write = os.pipe()
    os.set_blocking(write, False)
    try:
        assert bwrap_shim._record_or_drop(write, b"x" * (1 << 20)) is None, "what follows a gap is no prefix"
    finally:
        os.close(read)
