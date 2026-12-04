"""UX-1560: a make wrapper that cannot relay its `-jN` drops it and keeps the inherited auth, so the subtree stays in
the pool. Under a pool of 4, `make -j8` over `+$(MAKE) -j8 -f Inner.mk` peaks at most 4 on real makes 4.4.1 and
4.2.1, fifo or fd pool, with no token helper and with /proc unmounted (the relay cannot build a sub-pool; the
shell's `/dev/fd` test cannot run, the helper's `check` decides). A fifo reaches a make before 4.4 as a pair. With
neither /dev/fd nor a helper the unchecked pool is said on stderr.
"""

import os
import shutil
import subprocess

import pytest
import token_fault

from tests import jobserver_peak
from tests.unit import test_a_makes_own_width_is_a_ceiling_inside_the_pool as ceiling

pytestmark = pytest.mark.timeout(300)
JOBS = 12


def _no_proc():
    """An argv prefix that runs its command with /proc unmounted, or None on a host that cannot."""
    if not shutil.which("unshare"):
        return None
    for argv in (["unshare", "-m"], ["unshare", "-r", "-m"]):
        probe = subprocess.run([*argv, "sh", "-c", "umount -l /proc && ! [ -d /dev/fd/ ]"], capture_output=True)
        if probe.returncode == 0:
            return argv
    return None


NO_PROC = _no_proc()
needs_no_proc = pytest.mark.skipif(NO_PROC is None, reason="unshare cannot unmount /proc on this host")


@pytest.fixture(scope="module")
def helper():
    path = token_fault.build_helper()
    if path is None:
        pytest.fail("this tree's token.c did not build")
    return path


@pytest.fixture(scope="module", params=sorted(ceiling.VERSIONS))
def real_make(request, tmp_path_factory):
    return ceiling._real_make(request.param, tmp_path_factory)


def _pool(tmp_path, style):
    """A pool of 4 as a parent make hands it down: a FIFO, or a pipe's two ends (the write end writable)."""
    if style == "fifo":
        return ceiling._pool(tmp_path, style)
    r, w = os.pipe()
    os.write(w, ceiling.SEED)
    return os.open(f"/proc/self/fd/{r}", os.O_RDWR | os.O_NONBLOCK), f"{r},{w}", (r, w)


def _build(tmp_path, helper, make_dir, style, top, nested, token=True):
    work = tmp_path / "work"
    work.mkdir()
    ceiling._makefile(work, jobs=JOBS)
    if nested:
        (work / "Inner.mk").write_text((work / "Makefile").read_text())
        (work / "Makefile").write_text("all:\n\t+$(MAKE) -j8 -f Inner.mk\n")
    fd, auth, fds = _pool(tmp_path, style)
    env = ceiling._env(tmp_path, helper, make_dir, auth, "ceiling")
    if not token:
        env.pop("BGA_TOKEN")
    proc = subprocess.run(top, cwd=work, env=env, pass_fds=fds, capture_output=True, text=True, timeout=120)
    for extra in (fd, *fds):
        os.close(extra)
    assert proc.returncode == 0, proc.stderr
    peak, widths, running = jobserver_peak.peak(tmp_path / "widths.log")
    assert running == 0 and len(widths) == JOBS, proc.stderr
    return peak, proc.stderr


@pytest.mark.parametrize("style", ["fifo", "fd"])
def test_no_token_helper_drops_the_width_and_keeps_the_auth(tmp_path, helper, real_make, style):
    peak, stderr = _build(tmp_path, helper, real_make, style, ["make", "-j8"], nested=True, token=False)
    assert peak <= 4, f"{peak} at once under a pool of 4: {stderr}"
    assert "-j8 not applied, joining the pool uncapped" in stderr, stderr


@needs_no_proc
@pytest.mark.parametrize("style", ["fifo", "fd"])
def test_a_relay_with_no_proc_joins_the_pool_uncapped(tmp_path, helper, real_make, style):
    top = [*NO_PROC, "sh", "-c", "umount -l /proc && exec make -j8"]
    peak, stderr = _build(tmp_path, helper, real_make, style, top, nested=True)
    assert peak <= 4, f"{peak} at once under a pool of 4: {stderr}"
    assert "make-relay: jobserver unavailable" in stderr and "joining the pool uncapped" in stderr, stderr


@needs_no_proc
def test_an_fd_pool_neither_dev_fd_nor_a_helper_can_check_is_said(tmp_path, tmp_path_factory, helper):
    make44 = ceiling._real_make("4.4.1", tmp_path_factory)
    top = [*NO_PROC, "sh", "-c", "umount -l /proc && exec make -j8"]
    _, stderr = _build(tmp_path, helper, make44, "fd", top, nested=False, token=False)
    assert "/dev/fd unusable and no token helper: the pool" in stderr, stderr
