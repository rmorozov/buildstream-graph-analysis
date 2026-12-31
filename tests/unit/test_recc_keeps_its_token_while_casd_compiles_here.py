"""UX-3181: recc's `RECC_USE_JOBSERVER` gives the job's token back while casd runs the compile, which under a local
sandbox is this host's CPU; a sandbox that joins the pool gets it off, and one that does not is left alone."""

import pytest

from tests.unit.test_bwrap_shim import _argv_with_jobs, _argv_without_jobs, _build_with_kind

pytestmark = pytest.mark.usefixtures("pipes_let_go")

NAME = "RECC_USE_JOBSERVER"


def _argv(composed, jobs="-j4"):
    env = [] if composed is None else ["--setenv", NAME, composed]
    argv, _fd = _build_with_kind("cmake", bst_args=[*env, *_argv_with_jobs(jobs)], wrapper_dir="/w")
    return argv


def _seen(argv):
    """What the sandbox has: bwrap applies `--setenv` in order, so the last one."""
    values = [argv[at + 2] for at, word in enumerate(argv) if word == "--setenv" and argv[at + 1] == NAME]
    return values[-1] if values else None


@pytest.mark.parametrize("composed", ["1", "true", None])
def test_a_joined_sandbox_has_it_off(composed):
    """None: a recc.conf in the sandbox can turn it on too, and only an empty variable outranks the file."""
    argv = _argv(composed)
    assert any("--jobserver-auth=" in word for word in argv), "no auth: nothing here is under test"
    assert _seen(argv) == ""


@pytest.mark.parametrize("composed", ["1", None])
def test_a_sandbox_outside_the_pool_keeps_the_projects_own(composed):
    argv = _argv(composed, jobs="-j1")  # pinned
    assert not any("--jobserver-auth=" in word for word in argv)
    assert _seen(argv) == composed


def test_an_element_whose_auth_is_off_keeps_the_projects_own(monkeypatch):
    """cargo keeps an `--unsetenv` when its auth is taken away, so the injected words are not empty."""
    monkeypatch.setenv("BST_TRACE_JOBSERVER_AUTH_MAP", "off:core.bst")
    argv, _fd = _build_with_kind("cargo", bst_args=["--setenv", NAME, "1", *_argv_without_jobs()])
    assert not any("--jobserver-auth=" in word for word in argv)
    assert "CARGO_BUILD_JOBS" in argv, "nothing was injected: the case is the pinned one again"
    assert _seen(argv) == "1"
