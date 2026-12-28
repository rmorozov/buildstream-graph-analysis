"""UX-3184, UX-3361: `--wrapper-dir-mode replace` mounts no shipped wrapper, so an old make gets no `fifo:` and a ninja
that is no client keeps the recipe's own width."""

import pytest

from tests import jobserver_peak
from tests.shim_stand_in import Capture, tool_dir
from tools.native_trace import bwrap_shim


def _make(version):
    return jobserver_peak.pinned_make(jobserver_peak.MAKE_43) if version == "4.3" else jobserver_peak.client("make")


def _capture(tmp_path, mode, style="fifo", **env):
    (tmp_path / "operator").mkdir()
    over = {"BST_TRACE_WRAPPER_DIR_OVERRIDE": str(tmp_path / "operator"), "BST_TRACE_WRAPPER_MODE": mode}
    return Capture(tmp_path / "capture", tokens=3, style=style, **over, **env)


@pytest.mark.parametrize("version", ["4.3", "4.4.1"])
@pytest.mark.parametrize(
    "composed", [{"MAXJOBS": "4"}, {"JOBS": "-j4"}, {"MAKEFLAGS": "-j4"}], ids=lambda c: next(iter(c))
)
@pytest.mark.parametrize("mode,style", [("replace", "fifo"), ("replace", "fd"), ("augment", "fifo")])
@pytest.mark.parametrize("ninja", [False, True])
def test_the_recipes_make_starts(tmp_path, version, composed, mode, style, ninja):
    tools = {"make": _make(version)} | ({"ninja": jobserver_peak.client("ninja")} if ninja else {})
    (tmp_path / "Makefile").write_text('all:\n\t@echo "flags=$$MAKEFLAGS"\n')
    capture = _capture(tmp_path, mode, style)
    done = capture.run(f"make -f {tmp_path}/Makefile", tool_dir(tmp_path / "bin", tools), **composed)
    capture.close()
    assert done.returncode == 0, done.stderr
    if version == "4.4.1" and style == "fifo":
        assert "--jobserver-auth=fifo:" in done.stdout, "a make that reads the path lost it"


@pytest.mark.parametrize("composed", [{"MAXJOBS": "4"}, {"MAKEFLAGS": "-j4"}], ids=lambda c: next(iter(c)))
@pytest.mark.parametrize("mode", ["replace", "none"])
def test_an_absent_make_is_no_old_make(tmp_path, composed, mode):
    """x.py runs cargo with a width and no make: a pair would not outlive its Python."""
    capture = _capture(tmp_path, mode)
    if mode == "none":
        for name in ("BST_TRACE_WRAPPER_DIR", "BST_TRACE_WRAPPER_DIR_OVERRIDE", "BST_TRACE_WRAPPER_MODE"):
            del capture.env[name]
    done = capture.run("env", tool_dir(tmp_path / "bin", {}), **composed)
    capture.close()
    assert "--jobserver-auth=fifo:" in done.stdout


def test_a_make_that_did_not_answer_is_handed_no_path(tmp_path, monkeypatch):
    monkeypatch.setattr(bwrap_shim, "probe_make", lambda *_: {"available": None, "version": None})
    probe = {"jobs_present": "MAXJOBS", "make_wrapped": False}
    assert bwrap_shim.sandbox_make_auth_style(None, "bwrap", [], None, probe) == "fd"


@pytest.mark.parametrize("mode,own,policy", [("replace", False, "ninja_static"), ("replace", True, "ninja_wrapper"),
                                             ("augment", False, "ninja_wrapper")])  # fmt: skip
def test_a_ninja_no_wrapper_covers_keeps_the_recipes_width(tmp_path, mode, own, policy):
    old = tmp_path / "ninja"
    old.write_text("#!/bin/sh\necho 1.11.1\n")
    old.chmod(0o755)
    capture = _capture(tmp_path, mode)
    if own:
        (tmp_path / "operator/ninja").symlink_to(old)
    done = capture.run("env", tool_dir(tmp_path / "bin", {"ninja": old}), JOBS="-j4")
    capture.close()
    assert capture.policies() == [policy]
    assert ("JOBS=-j4" in done.stdout.splitlines()) == (policy == "ninja_static")
