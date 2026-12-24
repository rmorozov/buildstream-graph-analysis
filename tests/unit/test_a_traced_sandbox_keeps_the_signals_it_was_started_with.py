"""UX-2758: a sandboxed command starts with SIGPIPE and SIGXFSZ as `buildbox-run` left them, and the spine outlives its
own refused write, as a jobserver wrapper does its own refused line.

The shipped shim, under a parent whose own signals are set, over a stand-in bwrap that runs the command unsandboxed."""

import os
import pathlib
import resource
import shutil
import signal
import subprocess

import pytest

from tests import jobserver_peak
from tests.unit.test_bwrap_shim import REAL_BWRAP_ARGV
from tools.bst_native_build_tracer import write_bwrap_shim

SPINE_C = pathlib.Path(__file__).resolve().parents[2] / "tools" / "native_trace" / "spine.c"
CC = shutil.which("cc") or shutil.which("gcc")
needs_cc = pytest.mark.skipif(CC is None, reason="no C compiler on PATH")

#: A parent as `buildbox-run` 1.4 is (`PIPE`), and the other three it could be. It forks: an exec'd shim has no such parent.
PARENTS = {"neither": "", "pipe": "trap '' PIPE;", "xfsz": "trap '' XFSZ;", "both": "trap '' PIPE XFSZ;"}
#: The four ways the shim hands over to bwrap.
WAYS = ["exec", "tee", "proxy", "no-capture"]
LIMIT = 100_000
SHOWS = "grep SigIgn /proc/self/status"
PIPES = "{ yes 2>/dev/null || echo $? >&2; } | head -1"
PAST_LIMIT = "(ulimit -f 1; exec head -c 90000 /dev/zero >f) 2>/dev/null || echo $?"


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    where = tmp_path_factory.mktemp("shim")
    # bwrap's options end where the command starts: at the spine, or at the recipe's own shell
    (where / "real").write_text('#!/bin/sh\nuntil [ "$1" = sh ] || [ "${1##*/}" = spine ]; do shift; done\nexec "$@"\n')
    (where / "real").chmod(0o755)
    write_bwrap_shim(str(where))
    if CC:
        subprocess.run([CC, "-static", "-O2", "-o", where / "spine", SPINE_C], check=True)
    return where


def _env(built, at, spine=False):
    env = {name: value for name, value in os.environ.items() if not name.startswith("BST_TRACE")}
    env |= {"BST_TRACE_REAL_BWRAP": str(built / "real"), "BST_TRACE_BIND_SRC": str(at), "BST_TRACE_BIND_DST": "/x"}
    env |= {"BST_TRACE_PRELOAD_SO": "/x/hook.so", "BST_TRACE_LOG_DST": "/x/log", "BST_TRACE_LOG": str(at / "log")}
    return env | ({"BST_TRACE_SPINE": str(built / "spine")} if spine else {})


def _run(at, env, parent, program, command, limit=None):
    argv = [program, *REAL_BWRAP_ARGV[:-1], command]
    shell = ["sh", "-c", f'{PARENTS[parent]} "$@"; exit $?', "sh", *argv]
    lowered = (lambda: resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit))) if limit else None
    done = subprocess.run(shell, cwd=at, env=env, capture_output=True, text=True, timeout=60, preexec_fn=lowered)
    return done.returncode, done.stdout, done.stderr


def _way(way, env, at):
    if way == "tee":
        env["BST_TRACE_DIAGNOSTICS"] = str(at / "diagnostics")
    elif way == "proxy":
        from tools.native_trace.bwrap_shim import extract_element_name

        fifo = at / "proxies" / f"{extract_element_name(REAL_BWRAP_ARGV)}.fifo"
        fifo.parent.mkdir(parents=True)
        os.mkfifo(fifo)
        env["BST_TRACE_PROXY_DIR"] = str(at / "proxies")
    elif way == "no-capture":
        del env["BST_TRACE_BIND_SRC"]


@pytest.mark.parametrize("way", WAYS)
@pytest.mark.parametrize("parent", PARENTS)
def test_the_command_starts_with_what_the_shim_was_started_with(built, tmp_path, parent, way):
    env = _env(built, tmp_path)
    plain = _run(tmp_path, env, parent, str(built / "real"), SHOWS)
    _way(way, env, tmp_path)
    code, out, err = _run(tmp_path, env, parent, str(built / "bwrap"), SHOWS)
    assert (code, out) == plain[:2] and out.startswith("SigIgn:"), err
    assert list(tmp_path.glob("diagnostics.stderr/*")) or way != "tee"
    assert list(tmp_path.glob("proxies/*.done")) or way != "proxy"


@needs_cc
@pytest.mark.parametrize("spine", [False, True], ids=["spine-off", "spine-on"])
@pytest.mark.parametrize("parent", PARENTS)
def test_a_recipe_ends_as_it_does_without_the_shim(built, tmp_path, parent, spine):
    for recipe, default, ignored in ((PIPES, "141", "1"), (PAST_LIMIT, "153", "1")):
        env = _env(built, tmp_path, spine)
        plain = _run(tmp_path, env, parent, str(built / "real"), recipe)
        assert _run(tmp_path, env, parent, str(built / "bwrap"), recipe) == plain
        was_ignored = parent in ("both", "pipe" if recipe is PIPES else "xfsz")
        assert (ignored if was_ignored else default) in (plain[1] + plain[2]).split()
    assert not spine or "START" in (tmp_path / "log").read_text()


@needs_cc
@pytest.mark.parametrize("seize", [True, False], ids=["traced", "untraceable"])
@pytest.mark.parametrize("parent", PARENTS)
def test_a_spine_past_the_limit_lets_the_step_end_with_its_own_status(built, tmp_path, parent, seize):
    log = tmp_path / "log"
    env = _env(built, tmp_path, spine=True) | ({} if seize else {"BST_TRACE_SPINE_FAIL_SEIZE": "1"})
    log.write_bytes(b"\n" * (2 * LIMIT))
    step = f"{SHOWS}; true; exit 7"
    plain = _run(tmp_path, env, parent, str(built / "real"), step, LIMIT)
    assert _run(tmp_path, env, parent, str(built / "bwrap"), step, LIMIT) == plain
    assert plain[0] == 7 and log.stat().st_size == 2 * LIMIT


@needs_cc
@pytest.mark.parametrize("sig", [signal.SIGPIPE, signal.SIGXFSZ])
def test_a_step_ended_by_the_signal_is_reported_ended_by_it(built, tmp_path, sig):
    env = _env(built, tmp_path)
    done = subprocess.run([built / "spine", "--", "sh", "-c", f"kill -{int(sig)} $$"], env=env, timeout=60)
    assert done.returncode == -sig


def test_a_bwrap_that_cannot_run_is_said_on_a_closed_stderr_without_a_signal(built, tmp_path):
    env = _env(built, tmp_path) | {"BST_TRACE_REAL_BWRAP": str(tmp_path / "none")}
    read, write = os.pipe()
    os.close(read)
    done = subprocess.run(
        ["sh", "-c", '"$@"; exit $?', "sh", str(built / "bwrap"), *REAL_BWRAP_ARGV], env=env, stderr=write, timeout=60
    )
    os.close(write)
    assert done.returncode != 128 + signal.SIGPIPE


@pytest.mark.parametrize("stderr", ["full file", "closed pipe"])
@pytest.mark.parametrize("parent", PARENTS)
@pytest.mark.parametrize("tool", [["make", "-j4"], ["ninja"]], ids=" ".join)
def test_a_wrappers_line_that_is_refused_costs_the_line_alone(tmp_path, tool, parent, stderr):
    """With no token helper each says so before it runs the tool, which prints what it was started with."""
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / tool[0]).write_text(f"#!/bin/sh\n{SHOWS}\n")
    (tmp_path / "bin" / tool[0]).chmod(0o755)
    os.mkfifo(tmp_path / "pool")
    env = jobserver_peak.clean_env([jobserver_peak.WRAPPERS, tmp_path / "bin"])
    env["MAKEFLAGS"] = f" --jobserver-auth=fifo:{tmp_path / 'pool'}"
    env.pop("BGA_TOKEN", None)
    (tmp_path / "full").write_bytes(b"\n" * LIMIT)
    if stderr == "full file":
        refuses = os.open(tmp_path / "full", os.O_WRONLY | os.O_APPEND)
    else:
        read, refuses = os.pipe()
        os.close(read)

    def run(program, err):
        shell = ["sh", "-c", f'{PARENTS[parent]} "$@"; exit $?', "sh", program, *tool[1:]]
        lowered = lambda: resource.setrlimit(resource.RLIMIT_FSIZE, (LIMIT, LIMIT))
        done = subprocess.run(shell, env=env, stdout=subprocess.PIPE, stderr=err, timeout=60, preexec_fn=lowered)
        return done.returncode, done.stdout, done.stderr

    plain = run(str(tmp_path / "bin" / tool[0]), subprocess.PIPE)
    assert run(str(jobserver_peak.WRAPPERS / tool[0]), refuses)[:2] == plain[:2] and plain[0] == 0
    os.close(refuses)
    assert b"no token helper" in run(str(jobserver_peak.WRAPPERS / tool[0]), subprocess.PIPE)[2], "the line is said"
