"""UX-1912: a make the wrapper execs through `bga-token as` keeps the wrapper's pid, so its re-exec on a remade
makefile comes back through the wrapper in that pid with MAKE_RESTARTS one higher. On makes 4.2.1, 4.3 and 4.4.1,
under a pool, with no -j, a bare -j and -j1, it reads the remade makefile and exits 0; a wrapper that finds itself
with MAKE_RESTARTS unchanged still stops with 127."""

import os
import subprocess

import pytest

from tests.unit import test_a_makes_own_width_is_a_ceiling_inside_the_pool as ceiling
from tests.unit.test_a_fallback_that_cannot_relay_keeps_make_inside_the_pool import helper, real_make  # noqa: F401

pytestmark = [pytest.mark.timeout(120), pytest.mark.usefixtures("pipes_let_go")]
MAKEFILE = "include inc.mk\ninc.mk: ; @echo 'X := 1' > $@\nall: ; @echo ran X=$(X)\n"


@pytest.mark.parametrize("argv", [["make"], ["make", "-j"], ["make", "-j1"]], ids=["no -j", "bare -j", "-j1"])
@pytest.mark.parametrize("style", ["fifo", "fd"])
def test_a_remade_makefile_restarts_make_through_the_wrapper(tmp_path, helper, real_make, style, argv):  # noqa: F811
    work = tmp_path / "work"
    work.mkdir()
    (work / "Makefile").write_text(MAKEFILE)
    fd, auth, fds = ceiling._pool(tmp_path, style)
    env = ceiling._env(tmp_path, helper, real_make[0], auth, None)
    try:
        proc = subprocess.run([*argv, "all"], cwd=work, env=env, pass_fds=fds, capture_output=True, text=True)
    finally:
        os.close(fd)
    assert proc.returncode == 0, proc.stderr
    assert "ran X=1" in proc.stdout, proc.stdout


def test_a_wrapper_that_finds_itself_unrestarted_still_stops(tmp_path):
    """Same pid, same MAKE_RESTARTS: the wrapper resolved to itself, whatever make did."""
    script = f'. "{ceiling.WRAPPERS}/_common.sh"; bga_tool=make; BGA_WRAPPER_TOOL="make:$$:2" bga_run_make'
    env = dict(os.environ, MAKE_RESTARTS="2")
    proc = subprocess.run(["sh", "-c", script], env=env, capture_output=True, text=True)
    assert proc.returncode == 127 and "re-entered itself" in proc.stderr, proc
