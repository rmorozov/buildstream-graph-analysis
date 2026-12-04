"""UX-1620: a fork child that leaves by `exit()` has no START, so the hook writes no END for it.

A bash recipe whose pipeline stage and `( ... )` subshell fork and exit reads one END for the bash, after the
START of the `sleep` it ran 0.3 s later, in the build the hook takes from a WIPEONFORK page and in the pid-only
build a kernel before 4.14 gets.
"""

import os
import re
import shutil
import subprocess

import pytest

from tools import bst_native_build_tracer as tracer

CC = shutil.which("cc") or shutil.which("gcc")
pytestmark = pytest.mark.skipif(CC is None, reason="no C compiler on PATH")
RECIPE = "echo $$; echo x | cat >/dev/null; (echo y; true) >/dev/null; sleep 0.3; /bin/true"
LINE = re.compile(r"^(START|END) pid=(\d+) ppid=\d+ ts=([0-9.]+) .*? cmd=(.*)$")


@pytest.fixture(scope="module", params=["page", "pid-only"])
def hook(request, tmp_path_factory):
    where = tmp_path_factory.mktemp("hook") / "hook.so"
    flags = ["-DHOOK_PID_ONLY"] if request.param == "pid-only" else []
    subprocess.run([CC, "-shared", "-fPIC", "-O2", *flags, "-o", str(where), tracer._HOOK_C, "-ldl"], check=True)
    return str(where)


def test_the_bash_has_one_end_after_its_last_child_starts(hook, tmp_path):
    log = tmp_path / "trace.log"
    env = dict(os.environ, LD_PRELOAD=hook, BST_TRACE_LOG=str(log), BST_TRACE_ELEMENT="b.bst")
    env.pop("BST_TRACE_OPENS", None)
    bash = subprocess.run(["bash", "-c", RECIPE], env=env, check=True, capture_output=True, text=True).stdout.split()[0]
    lines = [LINE.match(line).groups() for line in log.read_text().splitlines()]

    ends = [float(ts) for event, pid, ts, _cmd in lines if event == "END" and pid == bash]
    (sleep_started,) = [float(ts) for event, _pid, ts, cmd in lines if event == "START" and cmd.startswith("sleep")]
    assert len(ends) == 1 and ends[0] > sleep_started, (ends, sleep_started, log.read_text())
