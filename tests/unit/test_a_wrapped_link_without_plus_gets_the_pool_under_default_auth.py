"""UX-1862: under the default `--jobserver-auth auto`, a wrapped link in a recipe line without `+` holds the pool.

The tracer's own `main` exports the request; the shim builds a make element's argv over a real FIFO pool of 4
(three bytes, one implicit slot), its fake bwrap answering `make --version` from the pinned make itself; that make
(4.4.1, 4.2.1, staged on first use) then runs under the shim's MAKEFLAGS with a wrapped fake `ld.lld` logging its
width through this tree's `bga-token`. make 4.4 hands a line without `+` `-2,-2` under an fd pair.
"""

import os
import subprocess

import pytest
import token_fault

from tests import jobserver_peak
from tools import bst_native_build_tracer as tracer
from tools import compat_clients, nix_store_fetch
from tools.native_trace import bwrap_shim

pytestmark = pytest.mark.timeout(300)
VERSIONS = {
    "4.4.1": lambda: compat_clients.PINS["make"][0],
    "4.2.1": lambda: nix_store_fetch.PINS["x86_64"]["paths"]["make-4.2"]["store_path"],
}


@pytest.fixture(scope="module")
def helper():
    path = token_fault.build_helper()
    if path is None:
        pytest.fail("this tree's token.c did not build")
    return path


@pytest.fixture(scope="module")
def makes():
    staged = {}
    saved = compat_clients.PINS["make"]
    for version, store in VERSIONS.items():
        compat_clients.PINS["make"] = (store(), "bin/make")
        try:
            staged[version] = jobserver_peak.client("make")
        finally:
            compat_clients.PINS["make"] = saved
    return staged


def _requested(monkeypatch, tmp_path, extra):
    """What the tracer's `main` exports for `--jobserver 4` plus `extra`, stopped before the build."""

    class Reached(Exception):
        pass

    def reached(*args, **kwargs):
        raise Reached

    for name in ("BST_TRACE_JOBSERVER_AUTH_REQUESTED", "BST_TRACE_JOBSERVER_LTO", "BST_TRACE_JOBSERVER_SUBPOOL"):
        monkeypatch.setenv(name, "stale")
    monkeypatch.setattr(tracer, "read_jobserver_metadata_for_build", reached)
    argv = ["run", "--jobserver", "4", *extra, str(tmp_path), str(tmp_path / "r.json"), "--", "bst", "build", "a.bst"]
    with pytest.raises(Reached):
        tracer.main(argv)
    return os.environ["BST_TRACE_JOBSERVER_AUTH_REQUESTED"]


def _link(monkeypatch, tmp_path, make, helper, plus, extra=()):
    """`(MAKEFLAGS the shim injects, the fd it opened, each wrapped link's width, make's result)`."""
    _requested(monkeypatch, tmp_path, list(extra))
    trace = tmp_path / "trace"
    trace.mkdir()
    pool = trace / "jobserver"
    os.mkfifo(pool)
    fd = os.open(pool, os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, b"abc")
    os.set_inheritable(fd, True)
    monkeypatch.setenv("BST_TRACE_JOBSERVER", str(pool))
    fake = tmp_path / "real-bwrap"
    fake.write_text(f'#!/bin/sh\ncase "$*" in *"make --version") exec "{make}" --version ;; esac\nexit 0\n')
    fake.chmod(0o755)
    try:
        argv = bwrap_shim.build_shim_argv(
            real_bwrap=str(fake),
            bst_args=["--unshare-pid", "--dir", "w", "--chdir", "w", "sh", "-c", "make"],
            bind_src=str(trace),
            bind_dst=str(trace),
            preload_so=f"{trace}/hook.so",
            trace_log=f"{trace}/trace.log",
            jobserver_fd=fd,
            element_kind="make",
        )
        makeflags = [argv[i + 2] for i in range(len(argv) - 2) if argv[i : i + 2] == ["--setenv", "MAKEFLAGS"]][-1]
        work, log = tmp_path / "work", tmp_path / "widths"
        work.mkdir()
        jobserver_peak.fake_tool(tmp_path / "bin", "ld.lld", log, sleep=0.2)
        (work / "Makefile").write_text(f"all:\n\t{'+' if plus else ''}ld.lld -o out a.o\n.PHONY: all\n")
        env = jobserver_peak.clean_env([jobserver_peak.WRAPPERS, tmp_path / "bin"])
        env |= {"BGA_TOKEN": helper, "MAKEFLAGS": makeflags}
        proc = subprocess.run(
            [make, "-C", str(work)], env=env, capture_output=True, text=True, pass_fds=(fd,), timeout=110
        )
        widths = jobserver_peak.peak(log)[1] if log.exists() else []
        return makeflags, fd, widths, proc
    finally:
        os.close(fd)


def test_the_default_request_reaches_the_shim_as_auto(monkeypatch, tmp_path):
    assert _requested(monkeypatch, tmp_path, []) == "auto"
    assert _requested(monkeypatch, tmp_path, ["--jobserver-auth", "fd"]) == "fd"


def test_make_4_4_hands_a_plain_link_the_pool_under_default_auth(monkeypatch, tmp_path, makes, helper):
    makeflags, _fd, widths, proc = _link(monkeypatch, tmp_path, makes["4.4.1"], helper, plus=False)
    assert proc.returncode == 0, proc.stderr
    assert makeflags == f"--jobserver-auth=fifo:{tmp_path}/trace/jobserver"
    assert "running on the implicit token" not in proc.stderr
    assert widths == [4], (widths, proc.stderr)


def test_make_4_2_keeps_the_fd_pair(monkeypatch, tmp_path, makes, helper):
    makeflags, fd, widths, proc = _link(monkeypatch, tmp_path, makes["4.2.1"], helper, plus=False)
    assert proc.returncode == 0, proc.stderr
    assert makeflags == f"--jobserver-auth={fd},{fd}"
    assert widths == [1], "make 4.2 closes the pair for a line without `+`: out of scope (UX-915)"


@pytest.mark.parametrize("extra", [(), ("--jobserver-auth", "fd")], ids=["auto", "fd"])
def test_a_plus_link_holds_the_pool_either_way(monkeypatch, tmp_path, makes, helper, extra):
    _makeflags, _fd, widths, proc = _link(monkeypatch, tmp_path, makes["4.4.1"], helper, plus=True, extra=extra)
    assert proc.returncode == 0, proc.stderr
    assert widths == [4], (widths, proc.stderr)


def test_an_explicit_fd_keeps_the_pair_and_its_implicit_token(monkeypatch, tmp_path, makes, helper):
    extra = ("--jobserver-auth", "fd")
    makeflags, fd, widths, proc = _link(monkeypatch, tmp_path, makes["4.4.1"], helper, plus=False, extra=extra)
    assert makeflags == f"--jobserver-auth={fd},{fd}"
    assert "jobserver unavailable (-2,-2): running on the implicit token" in proc.stderr
    assert widths == [1]
