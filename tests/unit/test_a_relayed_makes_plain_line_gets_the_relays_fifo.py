"""UX-1797: a relayed make that reads `fifo:` hands its plain recipe lines the relay's pipe as `fifo:/proc/self/fd/N`.

Real makes behind the `make` wrapper and this tree's relay, under a pool of 4 (three bytes, one implicit slot), each
case on a private TMPDIR holding a blank and a `$`, left empty. make 4.4.1 `-j4 -C work`: under a fifo pool a
wrapped link on a plain line runs wider than 1, under an fd pool make gets a pair (brk402); eight of them peak at
most 4, the vault gets its bytes back. A make 4.3 by path under an fd pool ends 0. make 4.3
gets the R,W pair and ends 0. The relay SIGKILLed mid-build: a late `setsid $(MAKE) &` ends 0 inside 10 s, at most
the pool wide. A close_fds child's make 4.4 runs -j1 and ends 0. `check` trusts a `/proc/self/fd/N` auth only as
the pipe `BGA_TOKEN_RELAY` names. A recipe clearing O_NONBLOCK on fd N leaves the relay draining and the books whole.
A nested `+` make whose `/proc/self/fd/N` names nothing (no /proc, or N closed) stays inside the pool. UX-1942: three
nested relays under soft 701 each offer fd 700; past the limit the line names the pair and no width; another holder's
fd 700 stays and the sub-pool takes 701.
"""

import os
import resource
import signal
import subprocess
import sys
import time

import pytest

from tests import jobserver_peak
from tests.unit import test_a_makes_own_width_is_a_ceiling_inside_the_pool as ceiling
from tests.unit.test_a_makes_own_width_is_a_ceiling_inside_the_pool import helper, make44  # noqa: F401

pytestmark = pytest.mark.timeout(300)
POOL = len(ceiling.SEED) + 1


@pytest.fixture(scope="module")
def make43(tmp_path_factory):
    out = tmp_path_factory.mktemp("make-4.3")
    shim = jobserver_peak.pinned_make(jobserver_peak.MAKE_43)
    (out / "make").write_text(open(shim).read().replace('--argv0 "$0"', "--argv0 make"))
    (out / "make").chmod(0o755)
    return out


def _setup(tmp_path, helper, make_dir, style="fifo"):  # noqa: F811
    """(work dir, vault fd, env, inherited fds, the private TMPDIR)."""
    work = tmp_path / "work"
    work.mkdir()
    fd, auth, fds = ceiling._pool(tmp_path, style)
    env = ceiling._env(tmp_path, helper, make_dir, auth, "ceiling")
    tmp = tmp_path / "t m$p"
    tmp.mkdir()
    env.update(TMPDIR=str(tmp), MAKE_TMPDIR=str(tmp), BGA_WRAPPER_ACQUIRE_MS="50")  # make reads MAKE_TMPDIR first
    return work, fd, env, fds, tmp


def _plain(work, jobs, extra=""):
    names = " ".join(f"t{i}" for i in range(jobs))
    (work / "Makefile").write_text(
        f'all: {names}\n\t@echo "$$MAKEFLAGS" > ../flags\n{names}:\n\tld.lld\n{extra}.PHONY: all {names}\n'
    )


def _run(tmp_path, work, fd, env, fds, tmp, jargs):
    try:
        proc = subprocess.run(
            ["make", "-C", "work", *jargs],
            cwd=tmp_path,
            env=env,
            pass_fds=fds,
            capture_output=True,
            text=True,
            timeout=120,
        )
        vault = os.read(fd, 64) if ceiling._readable(fd) else b""
    finally:
        for extra in (fd, *fds):
            os.close(extra)
    assert list(tmp.iterdir()) == [], "the relay left a file in TMPDIR"
    return proc, vault


@pytest.mark.parametrize("jobs", [1, 8])
@pytest.mark.parametrize("style", ["fifo", "fd"])
def test_a_plain_line_link_runs_wide_inside_the_relays_ceiling(tmp_path, helper, make44, style, jobs):  # noqa: F811
    work, fd, env, fds, tmp = _setup(tmp_path, helper, make44, style)
    _plain(work, jobs)
    proc, vault = _run(tmp_path, work, fd, env, fds, tmp, ["-j4"])
    assert proc.returncode == 0, proc.stderr
    peak, widths, running = jobserver_peak.peak(tmp_path / "widths.log")
    assert running == 0 and len(widths) == jobs, proc.stderr
    if style == "fd":  # brk402: a pair in is a pair out, the plain line at width 1 as before UX-1797
        assert "fifo:" not in (tmp_path / "flags").read_text(), proc.stderr
    else:
        assert "fifo:/proc/self/fd/" in (tmp_path / "flags").read_text(), proc.stderr
    if jobs == 1 and style == "fifo":
        assert widths[0] > 1, f"a plain line's link at width {widths[0]}: {proc.stderr}"
    assert peak <= 4, f"{peak} at once under a relay of 4"
    assert sorted(vault) == sorted(ceiling.SEED), vault


def test_make_43_gets_the_pair_and_ends_0(tmp_path, helper, make43):  # noqa: F811
    work, fd, env, fds, tmp = _setup(tmp_path, helper, make43)
    _plain(work, 4)
    proc, vault = _run(tmp_path, work, fd, env, fds, tmp, ["-j4"])
    assert proc.returncode == 0, proc.stderr
    assert "fifo:" not in (tmp_path / "flags").read_text(), (tmp_path / "flags").read_text()
    peak, widths, running = jobserver_peak.peak(tmp_path / "widths.log")
    assert running == 0 and len(widths) == 4 and peak <= POOL, (peak, proc.stderr)
    assert sorted(vault) == sorted(ceiling.SEED), vault


def test_a_recipe_that_clears_o_nonblock_on_fd_n_leaves_the_relays_reads_alone(tmp_path, helper, make44):  # noqa: F811
    work, fd, env, fds, tmp = _setup(tmp_path, helper, make44)
    clear = f"{sys.executable} -c 'import fcntl; fcntl.fcntl(700, fcntl.F_SETFL, 0)'"
    (work / "Makefile").write_text(f"all: a t0 t1\na:\n\t{clear}\nt0 t1:\n\tld.lld\n.PHONY: all a t0 t1\n")
    try:
        proc = subprocess.run(
            ["make", "-C", "work", "-j4"], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=30
        )
        vault = os.read(fd, 64) if ceiling._readable(fd) else b""
    finally:
        subprocess.run(["pkill", "-KILL", "-f", str(work)], check=False)
        os.close(fd)
    assert proc.returncode == 0, proc.stderr
    assert sorted(vault) == sorted(ceiling.SEED), vault
    peak, widths, running = jobserver_peak.peak(tmp_path / "widths.log")
    assert running == 0 and len(widths) == 2 and peak <= POOL, (peak, proc.stderr)
    assert list(tmp.iterdir()) == []


def test_a_late_make_after_a_sigkilled_relay_ends_inside_the_pool(tmp_path, helper, make44):  # noqa: F811
    work, fd, env, fds, tmp = _setup(tmp_path, helper, make44)
    late = " ".join(f"l{i}" for i in range(4))
    (work / "late.mk").write_text(f"all: {late}\n{late}:\n\tld.lld\n.PHONY: all {late}\n")
    (work / "Makefile").write_text(
        "all: a b\n\t@touch ../done\n"
        "a:\n\tsetsid sh -c 'while [ ! -e ../go ]; do sleep 0.05; done; $(MAKE) -f late.mk; echo $$? > ../late.rc'"
        " </dev/null >/dev/null 2>&1 &\n"
        "b:\n\tsleep 1\n.PHONY: all a b\n"
    )
    proc = subprocess.Popen(["make", "-C", "work", "-j4"], cwd=tmp_path, env=env, start_new_session=True)
    try:
        time.sleep(0.5)
        os.kill(proc.pid, signal.SIGKILL)  # the wrapper's pid is the relay's
        proc.wait(timeout=10)
        deadline = time.monotonic() + 10
        while not (tmp_path / "done").exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        (tmp_path / "go").touch()
        deadline = time.monotonic() + 10
        while not (tmp_path / "late.rc").exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert (tmp_path / "late.rc").exists(), "the late make did not end inside 10 s"
        assert (tmp_path / "late.rc").read_text().strip() == "0"
    finally:
        subprocess.run(["pkill", "-KILL", "-f", str(work)], check=False)
        os.close(fd)
    peak, widths, running = jobserver_peak.peak(tmp_path / "widths.log")
    assert running == 0 and len(widths) == 4 and peak <= POOL, (peak, widths)
    assert list(tmp.iterdir()) == [], "a file left in TMPDIR"


def test_a_close_fds_child_runs_its_make_at_j1_and_ends_0(tmp_path, helper, make44):  # noqa: F811
    work, fd, env, fds, tmp = _setup(tmp_path, helper, make44)
    inner = " ".join(f"i{i}" for i in range(3))
    (work / "inner.mk").write_text(f"all: {inner}\n{inner}:\n\tld.lld\n.PHONY: all {inner}\n")
    child = (
        "import subprocess; open('../inner.rc', 'w').write(str(subprocess.run(['make', '-f', 'inner.mk']).returncode))"
    )
    (work / "Makefile").write_text(f'all:\n\t{sys.executable} -c "{child}"\n.PHONY: all\n')
    proc, vault = _run(tmp_path, work, fd, env, fds, tmp, ["-j4"])
    assert proc.returncode == 0 and (tmp_path / "inner.rc").read_text() == "0", proc.stderr
    peak, widths, running = jobserver_peak.peak(tmp_path / "widths.log")
    assert running == 0 and len(widths) == 3 and peak == 1, (peak, proc.stderr)
    assert sorted(vault) == sorted(ceiling.SEED), vault


def _limit(soft):
    hard = resource.getrlimit(resource.RLIMIT_NOFILE)[1]
    return lambda: resource.setrlimit(resource.RLIMIT_NOFILE, (soft, max(soft, hard) if hard >= 0 else hard))


@pytest.mark.parametrize("soft", [512, 700])
def test_a_refused_dup_falls_back_to_the_pair_and_says_so_with_no_width(tmp_path, helper, make44, soft):  # noqa: F811
    """UX-1942: fd 700 out of reach; the line names the pair and what a plain line gets, never a width."""
    work, fd, env, fds, tmp = _setup(tmp_path, helper, make44)
    _plain(work, 2)
    try:
        proc = subprocess.run(
            ["make", "-C", "work", "-j4"],
            cwd=tmp_path,
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
            preexec_fn=_limit(soft),
        )
    finally:
        os.close(fd)
    assert proc.returncode == 0, proc.stderr
    line = [x for x in proc.stderr.splitlines() if "the sub-pool cannot be offered as fifo" in x]
    assert len(line) == 1 and "make gets the pair " in line[0] and "width" not in line[0], proc.stderr
    assert "fifo:" not in (tmp_path / "flags").read_text()
    assert list(tmp.iterdir()) == []


def test_three_nested_fifo_relays_under_soft_701_each_offer_fd_700(tmp_path, helper, make44):  # noqa: F811
    """UX-1942: each relay dup3s its sub-pool over the 700 it inherited, so no depth needs more than soft 701."""
    work, fd, env, fds, tmp = _setup(tmp_path, helper, make44)
    for level in (1, 2, 3):
        down = f"\t+$(MAKE) -f l{level + 1}.mk -j4\n" if level < 3 else "\t@true\n"
        (work / ("Makefile" if level == 1 else f"l{level}.mk")).write_text(
            f'all: p s\np:\n\t@echo "$$MAKEFLAGS" > ../flags{level}\ns:\n{down}.PHONY: all p s\n'
        )
    try:
        proc = subprocess.run(
            ["make", "-C", "work", "-j4"],
            cwd=tmp_path,
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
            preexec_fn=_limit(701),
        )
    finally:
        os.close(fd)
    assert proc.returncode == 0 and "cannot be offered" not in proc.stderr, proc.stderr
    for level in (1, 2, 3):
        assert "fifo:/proc/self/fd/700" in (tmp_path / f"flags{level}").read_text(), (level, proc.stderr)
    assert list(tmp.iterdir()) == []


@pytest.mark.parametrize("holder", ["a recipe's own fd 700", "a lifeline pipe at soft 761"])
def test_another_holders_fd_700_is_left_alone_and_the_sub_pool_takes_701(tmp_path, helper, make44, holder):  # noqa: F811
    """UX-1942: only a free 700 or the relay's own vault is replaced; the lifeline stands in for UX-1910's L."""
    work, fd, env, fds, tmp = _setup(tmp_path, helper, make44)
    (work / "inner.mk").write_text(
        'all:\n\t@readlink /proc/self/fd/700 > ../at700; echo "$$MAKEFLAGS" > ../flags\n.PHONY: all\n'
    )
    run, keep, limit = "$(MAKE) -f inner.mk -j4", (), None
    if holder.startswith("a recipe"):
        log = "os.dup2(os.open('../log', os.O_WRONLY | os.O_CREAT), 700)"
        run = f"{sys.executable} -c \"import os, sys; {log}; os.execvp(sys.argv[1], sys.argv[1:])\" {run}"
    else:
        r, w = os.pipe()
        os.dup2(w, 700, inheritable=True)
        os.close(w)
        keep, limit, life = (700,), _limit(761), f"pipe:[{os.fstat(700).st_ino}]"
    (work / "Makefile").write_text(f"all:\n\t+{run}\n.PHONY: all\n")
    try:
        proc = subprocess.run(
            ["make", "-C", "work"],
            cwd=tmp_path,
            env=env,
            pass_fds=keep,
            capture_output=True,
            text=True,
            timeout=120,
            preexec_fn=limit,
        )
    finally:
        for extra in (fd, *keep, *((r,) if keep else ())):
            os.close(extra)
    assert proc.returncode == 0, proc.stderr
    at700 = (tmp_path / "at700").read_text().strip()
    assert at700 == (str(tmp_path / "log") if not keep else life), (at700, proc.stderr)
    assert "fifo:/proc/self/fd/701" in (tmp_path / "flags").read_text(), proc.stderr


@pytest.mark.parametrize("named", ["its own", "another"])
def test_check_trusts_a_proc_self_fd_auth_only_as_the_relays_pipe(tmp_path, helper, named):  # noqa: F811
    r, w = os.pipe()
    sub = os.dup2(r, 700, inheritable=True)
    try:
        st = os.fstat(sub)
        pipe = f"{st.st_dev}:{st.st_ino}" if named == "its own" else f"{st.st_dev}:{st.st_ino + 1}"
        env = {"PATH": os.environ["PATH"], "MAKEFLAGS": " --jobserver-auth=fifo:/proc/self/fd/700"}
        env["BGA_TOKEN_RELAY"] = f"4@{pipe}"
        proc = subprocess.run([helper, "check"], env=env, pass_fds=(700,), capture_output=True, text=True)
    finally:
        for f in (r, w, 700):
            os.close(f)
    verdict = "trusted" if named == "its own" else "unrelated pipe pair"
    assert f"verdict\t{verdict}" in proc.stdout, proc.stdout + proc.stderr


def _nested(work, run, inner=3, per=4, jargs="-j8"):
    names = " ".join(f"i{i}" for i in range(per))
    (work / "inner.mk").write_text(f"all: {names}\n{names}:\n\tld.lld\n.PHONY: all {names}\n")
    subs = " ".join(f"s{i}" for i in range(inner))
    (work / "Makefile").write_text(f"all: {subs}\n{subs}:\n\t+@{run}-f inner.mk {jargs}\n.PHONY: all {subs}\n")


def _no_proc(tmp_path):
    """A script running its argv with a tmpfs over /proc in a private mount ns (`unshare -m`, else `-r -m`); None where
    both are refused."""
    for flags in ("-m", "-r -m"):
        script = tmp_path / "noproc"
        script.write_text(
            f"#!/bin/sh\nexec unshare {flags} --propagation private sh -c 'mount -t tmpfs t /proc && exec \"$@\"' sh \"$@\"\n"
        )
        script.chmod(0o755)
        probe = subprocess.run([str(script), "test", "!", "-e", "/proc/self"], capture_output=True)
        if probe.returncode == 0:
            return script
    return None


@pytest.mark.parametrize("fd_n", ["inherited, no /proc", "closed"])
def test_a_nested_make_whose_proc_fd_auth_names_nothing_stays_inside_the_pool(tmp_path, helper, make44, fd_n):  # noqa: F811
    """brk402: `fifo:/proc/self/fd/N` that does not resolve is the pair N,N and make's -j8 goes; a closed N is `-2,-2`
    with make's own -j8 kept (UX-2012), the pool untouched."""
    work, fd, env, fds, tmp = _setup(tmp_path, helper, make44)
    if fd_n == "closed":
        run = f"{sys.executable} -c 'import os, sys; os.close(700); os.execvp(sys.argv[1], sys.argv[1:])' make "
    else:
        script = _no_proc(tmp_path)
        if script is None:
            pytest.skip(
                "no private mount namespace here (neither unshare -m nor unshare -r -m, with a tmpfs over /proc)"
            )
        run = f"{script} make "
    _nested(work, run)
    proc, vault = _run(tmp_path, work, fd, env, fds, tmp, ["-j4"])
    assert proc.returncode == 0, proc.stderr
    peak, widths, running = jobserver_peak.peak(tmp_path / "widths.log")
    assert running == 0 and len(widths) == 12, proc.stderr
    if fd_n != "closed":
        assert peak <= POOL, f"{peak} at once under a pool of {POOL}: {proc.stderr}"
        assert "using -j1" not in proc.stderr, f"an inherited N not joined as N,N: {proc.stderr}"
    else:
        assert peak == 3 * 4, f"a closed N must keep make's own -j8 on all 3 x 4 jobs, not cap it: peak {peak}"
    assert sorted(vault) == sorted(ceiling.SEED), vault


@pytest.mark.parametrize("plus", ["+", ""])
def test_a_make_43_by_path_under_a_relayed_44_ends_0_on_an_fd_pool(tmp_path, helper, make44, make43, plus):  # noqa: F811
    """brk402: a pair in is a pair out, so the doctor's `fd:` remedy for `jobserver-abs-make` holds."""
    work, fd, env, fds, tmp = _setup(tmp_path, helper, make44, "fd")
    _nested(work, f"{make43 / 'make'} ", jargs="")
    if not plus:
        (work / "Makefile").write_text((work / "Makefile").read_text().replace("\t+@", "\t@"))
    proc, vault = _run(tmp_path, work, fd, env, fds, tmp, ["-j4"])
    assert proc.returncode == 0, proc.stderr
    peak, widths, running = jobserver_peak.peak(tmp_path / "widths.log")
    assert running == 0 and len(widths) == 12 and peak <= POOL, (peak, proc.stderr)
    assert sorted(vault) == sorted(ceiling.SEED), vault
