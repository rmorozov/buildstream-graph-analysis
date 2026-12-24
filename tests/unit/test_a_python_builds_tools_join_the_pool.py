"""UX-3064: a wheel's ninja and cargo, started by `python -m build` with no width composed, take their jobs from the pool."""

import json
import os
import shutil
import time

import pytest

from bga import disclosure
from tests import jobserver_peak
from tests.shim_stand_in import Capture, tool_dir
from tools import jobserver_preflight
from tools.bst_native_build_tracer import compile_token
from tools.jobserver.shim_policy import builds_a_wheel, kind_job_env, recipe_promise
from tools.native_trace import bwrap_shim

NAMED, SHARED = "/buildstream/p/p.bst", "/buildstream-build"
BUILD = "python3 -P -mbuild --no-isolation --wheel --outdir d . || python3 -minstaller d/*.whl --destdir i"
CLIENT, HOLDER = {"available": True, "jobserver_client": True}, {"available": True, "jobserver_client": False}
ABSENT = {"available": False, "jobserver_client": None}
AUTH = "--jobserver-auth=fifo:/f"


@pytest.fixture
def wheel(tmp_path):
    """`run(backend, tools, ...)`: a wheel whose backend is the argv `backend`; (exit, peak, tokens home, policy)."""

    def run(backend, tools, root=NAMED, kinds=None, style="fifo", capture_env=None, **composed):
        capture = Capture(
            tmp_path / "capture", kinds={"p.bst": "pyproject"} if kinds is None else kinds, style=style,
            **(capture_env or {}),
        )  # fmt: skip
        if shutil.which("cc") or shutil.which("gcc"):
            compile_token(str(capture.bind))
        work, log = tmp_path / "work", tmp_path / "log"
        work.mkdir()
        jobserver_peak.ninja_jobs(work, log, count=8, sleep=0.25)
        targets = " ".join(f"o{n}" for n in range(4))
        job = f"@echo $$(date +%s.%N) +1 >> {log}; sleep 0.2; echo $$(date +%s.%N) -1 >> {log}"
        (work / "Makefile").write_text(f"all: {targets}\n{targets}:\n\t{job}\n")
        (tmp_path / "mod").mkdir()
        (tmp_path / "mod/build.py").write_text(f"import subprocess, sys\nsys.exit(subprocess.call({backend!r}))\n")
        path = tool_dir(tmp_path / "bin", {"python3": shutil.which("python3"), **tools})
        done = capture.run(f"cd {work}; {BUILD}", path, root, PYTHONPATH=str(tmp_path / "mod"), **composed)
        assert done.returncode == 0, done.stderr
        return jobserver_peak.peak(log)[0], capture.close(), capture.policies()[-1]

    return run


def _ninja():
    return {"ninja": jobserver_peak.client("ninja")}


@pytest.mark.parametrize("root,kinds", [(NAMED, None), (SHARED, {})])
@pytest.mark.parametrize("style", ["fifo", "fd"])
def test_a_ninja_client_holds_to_the_pool(wheel, root, kinds, style):
    """One token and the sandbox's own slot; a shared build root names no element, so the command says it is a wheel."""
    assert wheel(["ninja"], _ninja(), root, kinds, style) == (2, 1, "ninja_client")


def test_without_the_kind_the_same_ninja_reads_the_hosts_width(wheel):
    peak, home, policy = wheel(["ninja", "-j6"], _ninja(), kinds={"p.bst": "manual"})
    assert (peak, home, policy) == (6, 1, "unknown_kind")


def test_a_make_a_setup_py_starts_stays_serial(wheel):
    """No ninja in the sandbox: the auth is cargo's alone."""
    assert wheel(["make"], {"make": jobserver_peak.client("make")}) == (1, 1, "pyproject")


@pytest.mark.parametrize("tools", [_ninja, dict])
def test_a_notparallel_wheel_gets_nothing(tools):
    """cargo ignores `CARGO_BUILD_JOBS` once it has an auth, so 1 has to keep the auth out."""
    probe = CLIENT if tools is _ninja else ABSENT
    promise = recipe_promise(["--setenv", "CARGO_BUILD_JOBS", "1"])
    assert kind_job_env("pyproject", AUTH, probe, "/w", promise) == ([], [], "unknown_kind")
    promise = recipe_promise(["--setenv", "CARGO_BUILD_JOBS", "4"])
    assert kind_job_env("pyproject", AUTH, probe, "/w", promise)[2] != "unknown_kind"


@pytest.mark.parametrize(
    "probe,wrappers,pairs",
    [
        (CLIENT, None, [("MAKEFLAGS", AUTH)]),
        (HOLDER, "/w", [("MAKEFLAGS", AUTH)]),
        (HOLDER, None, []),
        (ABSENT, "/w", [("CARGO_MAKEFLAGS", AUTH)]),
        (None, "/w", [("CARGO_MAKEFLAGS", AUTH)]),
    ],
)
def test_what_each_sandbox_is_handed(probe, wrappers, pairs):
    given = [pair for pair in kind_job_env("pyproject", AUTH, probe, wrappers)[0] if pair != ("JOBS", "")]
    assert given == pairs


@pytest.mark.parametrize("version,seen", [("4.4.1", ["CARGO_MAKEFLAGS"]), ("4.3", []), (None, ["CARGO_MAKEFLAGS"])])
@pytest.mark.parametrize("style", ["fifo", "fd"])
def test_a_crates_build_script_never_hands_an_old_make_a_path(tmp_path, version, seen, style):
    """cargo gives `CARGO_MAKEFLAGS` to a build script, and openssl-src gives that to make; Python closes a pair's fds."""
    tools = {"python3": shutil.which("python3")}
    if version:
        (tmp_path / "make").write_text(f"#!/bin/sh\necho GNU Make {version}\n")
        (tmp_path / "make").chmod(0o755)
        tools["make"] = tmp_path / "make"
    capture = Capture(tmp_path / "capture", kinds={"p.bst": "pyproject"}, style=style)
    done = capture.run("env", tool_dir(tmp_path / "bin", tools))
    capture.close()
    auths = [line for line in done.stdout.splitlines() if "--jobserver-auth=" in line]
    assert [line.split("=")[0] for line in auths] == seen
    assert all("--jobserver-auth=fifo:" in line for line in auths)
    assert not (capture.bind / "jsgate_state").exists(), "a sandbox with no make in the pool speaks for the capture's"


def test_a_composed_makeflags_keeps_its_words(tmp_path):
    capture = Capture(tmp_path / "capture", kinds={"p.bst": "pyproject"})
    done = capture.run("env", tool_dir(tmp_path / "bin", _ninja()), MAKEFLAGS="V=1")
    capture.close()
    flags = next(line for line in done.stdout.splitlines() if line.startswith("MAKEFLAGS="))
    assert flags.startswith("MAKEFLAGS=V=1 --jobserver-auth=fifo:")


@pytest.mark.parametrize("roots", [("/buildstream/p/a.bst", "/buildstream/p/b.bst"), (SHARED, SHARED),
                                   ("/buildstream/p/x/y.bst", "/buildstream/p/x_y.bst")])  # fmt: skip
def test_one_elements_ninja_never_answers_for_another(tmp_path, roots):
    capture = Capture(tmp_path / "capture")
    bare, with_ninja = tool_dir(tmp_path / "bare", {}), tool_dir(tmp_path / "bin", _ninja())
    capture.run("true", bare, roots[0], JOBS="4")
    capture.run("true", with_ninja, roots[1], JOBS="4")
    capture.close()
    assert capture.policies() == ["jobs_env", "ninja_client"]


def test_a_probe_that_timed_out_is_asked_again(tmp_path):
    slow, cache = tmp_path / "slow", tmp_path / "cache.json"
    slow.write_text("#!/bin/sh\nsleep 5\n")
    slow.chmod(0o755)
    assert bwrap_shim.probe_ninja(str(slow), [], str(cache), timeout=0.1)["available"] is False
    assert bwrap_shim.probe_make(str(slow), [], str(cache), timeout=0.1)["available"] is None
    assert not cache.exists()


PLUGIN = (  # buildstream-plugins-community 2.6.0's `pyproject.yaml`, as BuildStream 2.8.2 batches it
    "(set -ex; sh -c -e 'python -P -mbuild --no-isolation --wheel --outdir /b/dist  .\n') || (echo Command ; exit 1)\n"
    "(set -ex; sh -c -e 'python -P -minstaller /b/dist/*.whl --destdir /buildstream-install\n') || (echo Command ; exit 1)\n"
)


@pytest.mark.parametrize(
    "old,new", [("", ""), ("python -P -m", "python3.12 -m "), ("python -P", "cd x; A=b /usr/bin/python3")]
)
def test_a_command_that_builds_a_wheel(old, new):
    assert builds_a_wheel(["sh", "-c", "-e", PLUGIN.replace(old, new)])


@pytest.mark.parametrize("old,new", [("-minstaller", "-mother"), ("-mbuild", "-mbuild_ext"), ("--wheel", "--sdist"),
                                     ("python", "meson"), (" .\n", " .; make>log\n"), (" .\n", " .\n make\\\n all")])  # fmt: skip
def test_a_command_that_does_not(old, new):
    assert old in PLUGIN and not builds_a_wheel(["sh", "-c", "-e", PLUGIN.replace(old, new)])


def test_a_long_script_is_read_in_a_moment():
    script = "python -m build " * 20000
    start = time.monotonic()
    assert not builds_a_wheel([script])
    assert time.monotonic() - start < 5


@pytest.mark.parametrize("composed", [{"MAXJOBS": "4"}, {"MAKEFLAGS": "-j4"}], ids=lambda c: next(iter(c)))
@pytest.mark.parametrize("make", [None, "4.3", "4.4.1"])
@pytest.mark.parametrize("style", ["fifo", "fd"])
def test_a_composed_width_leaves_a_wheels_cargo_a_path(tmp_path, composed, make, style):
    """A pair's fds are closed by the wheel's Python, so the auth is a path, or none beside an old unwrapped make."""
    makes = {
        "4.3": lambda: jobserver_peak.pinned_make(jobserver_peak.MAKE_43),
        "4.4.1": lambda: jobserver_peak.client("make"),
    }
    tools = {"make": makes[make]()} if make else {}
    capture = Capture(tmp_path / "capture", kinds={"p.bst": "pyproject"}, style=style)
    done = capture.run("env", tool_dir(tmp_path / "bin", tools), **composed)
    capture.close()
    auths = [word for word in done.stdout.split() if "--jobserver-auth=" in word]
    assert all("auth=fifo:" in word for word in auths)
    assert not (auths and "-j4" in done.stdout), "the pool's word replaces the recipe's width"
    assert bool(auths) == (style == "fifo" or make != "4.3")


def test_a_named_kind_is_not_read_off_the_command(tmp_path):
    capture = Capture(tmp_path / "capture", kinds={"p.bst": "manual"})
    capture.run(f"true || {BUILD}", tool_dir(tmp_path / "bin", {}))
    capture.close()
    row = json.loads(capture.decisions.read_text().split("\n")[1])
    assert (row["kind"], row["policy"]) == ("manual", "unknown_kind")


def test_cargo_under_a_wheel_holds_to_the_pool(tmp_path):
    from tests.unit import test_cargo_takes_its_rustc_jobs_from_the_pool as cargo

    ws, log, wrapper = tmp_path / "ws", tmp_path / "log", tmp_path / "rustc-wrapper"
    ws.mkdir()
    cargo._workspace(ws)
    log.write_text("")
    wrapper.write_text(cargo.WRAPPER)
    wrapper.chmod(0o755)
    (tmp_path / "mod").mkdir()
    (tmp_path / "mod/build.py").write_text(
        "import subprocess\nsubprocess.check_call(['cargo', 'build', '--offline'])\n"
    )
    capture = Capture(tmp_path / "capture", kinds={"p.bst": "pyproject"})
    tools = {name: shutil.which(name) for name in ("python3", "cargo", "rustc")}
    done = capture.run(
        f"cd {ws}/app; {BUILD}", tool_dir(tmp_path / "bin", tools), PYTHONPATH=str(tmp_path / "mod"),
        RUSTC_WRAPPER=str(wrapper), WIDTHS_LOG=str(log), CARGO_HOME=str(tmp_path / "home"), HOME=str(tmp_path),
        CARGO_BUILD_JOBS="6", RUSTUP_HOME=os.environ.get("RUSTUP_HOME", os.path.expanduser("~/.rustup")),
    )  # fmt: skip
    assert done.returncode == 0, done.stderr
    top, widths, _ = jobserver_peak.peak(log)
    assert (top, len(widths), capture.close()) == (2, cargo.LEAVES + 1, 1)


def test_a_wheel_shares_no_makes_answer_under_a_shared_root(monkeypatch):
    monkeypatch.setenv("BST_TRACE_JOBSERVER", "/t/js.fifo")
    assert bwrap_shim._probe_cache(["--dir", SHARED], "make", "pyproject") is None
    assert bwrap_shim._probe_cache(["--dir", SHARED], "make", "manual"), "UX-3360: the tracer reads it back"


def test_a_make_that_did_not_answer_gives_a_wheel_no_path(monkeypatch):
    monkeypatch.setattr(bwrap_shim, "probe_make", lambda *_: {"available": None, "version": None})
    ctx = {"bind_src": "/b", "bind_dst": "/b", "pool": {"fifo": "/b/f"}, "real_bwrap": "b", "make_cache": None}
    assert bwrap_shim._compiler_safe_makeflags("--jobserver-auth=3,3", "pyproject", [], ctx) is None


def test_the_preflight_and_the_report_know_the_policy():
    said = []
    jobserver_preflight._environment_hazards(
        "pyproject", {"MAKEFLAGS": "V=1"}, lambda *hit: said.append(hit[0]), "JOBS=%"
    )
    jobserver_preflight._environment_hazards("pyproject", {"MAKEFLAGS": "-j4"}, lambda *hit: said.append(hit[0]))
    assert said == ["jobserver-makeflags-append"], "one kept beside the auth, one replaced by it"
    assert "pyproject" in disclosure._JOBSERVER_WORDS


@pytest.mark.parametrize("composed", [{"MAXJOBS": "4"}, {"MAKEFLAGS": "-j4"}], ids=lambda c: next(iter(c)))
def test_a_pinned_wheel_under_the_fd_style_is_handed_no_path(tmp_path, composed):
    capture = Capture(tmp_path / "capture", kinds={"p.bst": "pyproject"}, style="fd")
    done = capture.run("env", tool_dir(tmp_path / "bin", {}), CARGO_BUILD_JOBS="1", **composed)
    capture.close()
    assert "auth=fifo:" not in done.stdout, "cargo under a path reads no width of its own"
