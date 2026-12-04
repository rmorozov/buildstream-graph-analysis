"""UX-1631: every wrapper sources `_common.sh` where no positional parameters are set, so bash starts it in time
linear in its argv (bash 5.2's `.` is quadratic in them: 0.075 s at 8000, 0.949 s at 32000 for the `make` wrapper).

32000 arguments under bash, no auth, a stub tool: CPU seconds under 8x those at 8000 (quadratic is 16x), the shape
UX-1670 gave the make scan's bounds, and under 10 s.
"""

import resource
import shutil
import subprocess

import pytest

from tests import jobserver_peak

WRAPPERS = jobserver_peak.WRAPPERS
TOOLS = ["make", "ninja", "ctest", "ld.lld", "ld.gold", "lld", "lld-link", "mold", "flto/gcc", "flto/g++", "flto/cc"]
TOOLS += ["flto/c++"]
pytestmark = pytest.mark.skipif(not shutil.which("bash"), reason="this shell is not installed on the host")


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    stubs = tmp_path_factory.mktemp("stubs")
    for tool in TOOLS:
        stub = stubs / tool.rpartition("/")[2]
        stub.write_text("#!/bin/sh\nexit 0\n")
        stub.chmod(0o755)
    return {**jobserver_peak.clean_env([WRAPPERS, WRAPPERS / "flto", stubs]), "MAKEFLAGS": ""}


def _cpu(env, tool, argv):
    """Best of two: the wrapper's user+sys seconds, from rusage; a loaded runner stretches the wall, not the CPU."""
    best = float("inf")
    for _ in range(2):
        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        done = subprocess.run(["bash", str(WRAPPERS / tool), *argv], env=env, capture_output=True, timeout=80)
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        assert done.returncode == 0, done.stderr[-2000:]
        best = min(best, (after.ru_utime - before.ru_utime) + (after.ru_stime - before.ru_stime))
    return best


@pytest.mark.parametrize("tool", TOOLS)
def test_32000_arguments_start_a_wrapper_in_linear_time(env, tool):
    word = "-j1" if tool == "make" else "x.o"
    small, large = _cpu(env, tool, [word] * 8000), _cpu(env, tool, [word] * 32000)
    assert large < 10, f"{tool}: {large:.2f} s of CPU at 32000 arguments"
    assert large < 8 * max(small, 0.05), f"{tool}: {small:.3f} s at 8000 -> {large:.3f} s at 32000"
