"""UX-1560: a make wrapper that cannot relay its `-jN` drops it and keeps the inherited auth, so the subtree stays in
the pool. Under a pool of 4, `make -j8` over `+$(MAKE) -j8 -f Inner.mk` peaks at most 4 on makes 4.4.1, 4.2.1 and
the host's, each with argv[0] its own path as a real binary has, fifo or fd pool, MAKEFLAGS with and without `--`,
with no token helper and with /proc unmounted (the relay cannot build a sub-pool; the shell's `/dev/fd` test cannot
run, the helper's `check` verdict line decides). The relay hands a make before 4.4 a fifo as a pair; with no helper
such a make runs serial and says so. With neither /dev/fd nor a helper the unchecked pool is said; a note to a full
stderr is not fatal.
"""

import fcntl
import os
import shutil
import subprocess

import pytest
import token_fault

from tests import jobserver_peak
from tests.unit import test_a_makes_own_width_is_a_ceiling_inside_the_pool as ceiling
from tools import compat_clients

pytestmark = pytest.mark.timeout(300)
JOBS = 12
TAILS = {"no vars": "", "vars": " -- V=x\\ y"}
TOP = ["make", "-j8"]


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
NO_PROC_TOP = [*(NO_PROC or []), "sh", "-c", "umount -l /proc && exec make -j8"]


@pytest.fixture(scope="module")
def helper():
    path = token_fault.build_helper()
    if path is None:
        pytest.fail("this tree's token.c did not build")
    return path


@pytest.fixture(scope="module", params=[*sorted(ceiling.VERSIONS), "host"])
def real_make(request, tmp_path_factory):
    """(argv[0] its own path, as a binary exec'd by path: the pinned make's own shim; argv[0] `make`, as the relay's
    `--argv0` gives a binary: `_real_make`'s shim); the host's make for both."""
    out = tmp_path_factory.mktemp(f"binary-make-{request.param}")
    if request.param == "host":
        if not shutil.which("make"):
            pytest.skip("GNU make is not installed on the host")
        os.symlink(shutil.which("make"), out / "make")
        return out, out
    saved = compat_clients.PINS["make"]
    compat_clients.PINS["make"] = (ceiling.VERSIONS[request.param](), "bin/make")
    try:
        os.symlink(jobserver_peak.client("make"), out / "make")
    finally:
        compat_clients.PINS["make"] = saved
    return out, ceiling._real_make(request.param, tmp_path_factory)


def _reads_fifo(make_dir):
    return "jobserver-style" in subprocess.run([make_dir / "make", "--help"], capture_output=True, text=True).stdout


def _pool(tmp_path, style):
    """A pool of 4 as a parent make hands it down: a FIFO, or a pipe's two ends (the write end writable)."""
    if style == "fifo":
        return ceiling._pool(tmp_path, style)
    r, w = os.pipe()
    os.write(w, ceiling.SEED)
    return os.open(f"/proc/self/fd/{r}", os.O_RDWR | os.O_NONBLOCK), f"{r},{w}", (r, w)


def _build(tmp_path, helper, make_dir, style, top, nested, token=True, tail=""):
    work = tmp_path / "work"
    work.mkdir()
    ceiling._makefile(work, jobs=JOBS)
    if nested:
        (work / "Inner.mk").write_text((work / "Makefile").read_text())
        (work / "Makefile").write_text("all:\n\t+$(MAKE) -j8 -f Inner.mk\n")
    fd, auth, fds = _pool(tmp_path, style)
    env = ceiling._env(tmp_path, helper, make_dir, auth, "ceiling", flags=" --jobserver-auth={auth}" + tail)
    if not token:
        env.pop("BGA_TOKEN")
    proc = subprocess.run(top, cwd=work, env=env, pass_fds=fds, capture_output=True, text=True, timeout=120)
    for extra in (fd, *fds):
        os.close(extra)
    assert proc.returncode == 0, proc.stderr
    peak, widths, running = jobserver_peak.peak(tmp_path / "widths.log")
    assert running == 0 and len(widths) == JOBS, proc.stderr
    return peak, proc.stderr


@pytest.mark.parametrize("tail", sorted(TAILS))
@pytest.mark.parametrize("style", ["fifo", "fd"])
def test_no_token_helper_drops_the_width_and_keeps_the_auth(tmp_path, helper, real_make, style, tail):
    peak, stderr = _build(tmp_path, helper, real_make[0], style, TOP, nested=True, token=False, tail=TAILS[tail])
    if style == "fifo" and not _reads_fifo(real_make[0]):
        assert "no fifo auth in this make: -j8 runs serial" in stderr, stderr
        return
    assert peak <= 4, f"{peak} at once under a pool of 4: {stderr}"
    assert "-j8 not applied, joining the pool uncapped" in stderr, stderr


@needs_no_proc
@pytest.mark.parametrize("tail", sorted(TAILS))
@pytest.mark.parametrize("style", ["fifo", "fd"])
def test_a_relay_with_no_proc_joins_the_pool_uncapped(tmp_path, helper, real_make, style, tail):
    peak, stderr = _build(tmp_path, helper, real_make[1], style, NO_PROC_TOP, nested=True, tail=TAILS[tail])
    assert peak <= 4, f"{peak} at once under a pool of 4: {stderr}"
    assert "make-relay: jobserver unavailable" in stderr and "joining the pool uncapped" in stderr, stderr


@needs_no_proc
def test_an_fd_pool_neither_dev_fd_nor_a_helper_can_check_is_said(tmp_path, tmp_path_factory, helper):
    make44 = ceiling._real_make("4.4.1", tmp_path_factory)
    _, stderr = _build(tmp_path, helper, make44, "fd", NO_PROC_TOP, nested=False, token=False)
    assert "/dev/fd unusable and no token helper: the pool" in stderr, stderr


def _high_pipe():
    """A pipe whose ends sit past 22, so dup2 onto 20-22 never replaces one of them."""
    ends = os.pipe()
    high = tuple(fcntl.fcntl(e, fcntl.F_DUPFD_CLOEXEC, 30) for e in ends)
    for e in ends:
        os.close(e)
    return high


@needs_no_proc
def test_only_the_helpers_verdict_line_trusts_a_pair(helper):
    """One pipe's two ends are trusted; two pipes, a closed fd, or an auth echoing a verdict are not."""
    a, b = _high_pipe(), _high_pipe()
    for dst, src in {20: a[0], 21: b[1], 22: a[1]}.items():
        os.dup2(src, dst)
    common = jobserver_peak.WRAPPERS / "_common.sh"
    script = f'umount -l /proc && BGA_TOKEN=$0 && . {common} && for a; do bga_trusted "$a" && echo "$a"; done; :'
    auths = ["20,22", "20,21", "20,23", "20,22verdict-trusted"]
    done = subprocess.run(
        [*NO_PROC, "sh", "-c", script, helper, *auths], pass_fds=(20, 21, 22), capture_output=True, text=True
    )
    for fd in (20, 21, 22, *a, *b):
        os.close(fd)
    assert done.stdout.split() == ["20,22"], done.stdout + done.stderr


def test_a_note_to_a_full_stderr_is_not_fatal(tmp_path, tmp_path_factory, helper):
    work = tmp_path / "work"
    work.mkdir()
    ceiling._makefile(work, jobs=2, recipe="true")  # the make wrapper's note alone
    fd, auth, fds = _pool(tmp_path, "fd")
    env = ceiling._env(tmp_path, helper, ceiling._real_make("4.4.1", tmp_path_factory), auth, "ceiling")
    env.pop("BGA_TOKEN")
    with open("/dev/full", "w") as full:
        done = subprocess.run(TOP, cwd=work, env=env, pass_fds=fds, stderr=full, timeout=60)
    for extra in (fd, *fds):
        os.close(extra)
    assert done.returncode == 0
