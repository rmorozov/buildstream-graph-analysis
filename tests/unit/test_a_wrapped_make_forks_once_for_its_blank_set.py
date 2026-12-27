"""UX-1927: a wrapped make builds the blank set once per process, and only when a fifo auth needs it.

The wrapper's pid is traced (`strace -f`, clone, clone3, fork, vfork) from its start to its first exec of a path
outside `wrappers/`: one `make -j4` with MAKEFLAGS empty forks 5 times, not 6, on dash and bash; the fifo->pair path of
a make before 4.4 stays at 9, and 4.4.1's at 7. MAKEFLAGS unset gives rc 0 under `set -u`. `bga_mf_split` gives
main's head and tail on 24 values, bar a tab before `--`, which becomes a space (make reads both alike), and a newline
beside it, which is no blank to make (UX-3661).
"""

import os
import shutil
import subprocess

import pytest

from tests import jobserver_peak, token_fault

WRAPPERS = jobserver_peak.WRAPPERS
SHELLS = [s for s in ("dash", "bash") if shutil.which(s)]
COMMON = WRAPPERS / "_common.sh"
STRACE = shutil.which("strace")


def _can_trace(tmp_path):
    if not STRACE:
        return False
    probe = subprocess.run(
        [STRACE, "-f", "-e", "trace=clone", "-o", str(tmp_path / "probe"), "true"], capture_output=True, timeout=30
    )
    return probe.returncode == 0


@pytest.fixture(scope="module")
def traced(tmp_path_factory):
    if not _can_trace(tmp_path_factory.mktemp("probe")):
        pytest.skip("no working strace: the fork count cannot be read")


@pytest.fixture(scope="module")
def helper():
    path = token_fault.build_helper()
    if path is None:
        pytest.fail("this tree's token.c did not build")
    return path


@pytest.fixture(scope="module")
def make_dirs(tmp_path_factory):
    """`make_dirs[version]`: a directory whose `make` is that pinned version's shim."""
    from tools import compat_clients

    out = {}
    for version, store in (("4.3", jobserver_peak.MAKE_43), ("4.4.1", compat_clients.PINS["make"][0])):
        shim = jobserver_peak.pinned_make(store)
        d = tmp_path_factory.mktemp(f"make-{version}")
        (d / "make").symlink_to(shim)
        out[version] = d
    return out


def forks(shell, env, args, tmp_path):
    """Clone-family calls the wrapper's own pid makes before it first execs a path outside `wrappers/`."""
    log = tmp_path / "strace.log"
    cmd = [STRACE, "-f", "-e", "trace=clone,clone3,fork,vfork,execve", "-o", str(log), shell, str(WRAPPERS / "make")]
    run = subprocess.run([*cmd, *args], env=env, capture_output=True, text=True, timeout=120, cwd=tmp_path)
    lines = log.read_text().splitlines()
    assert lines, "strace wrote nothing"
    root = lines[0].split()[0]
    count = 0
    for i, line in enumerate(lines):
        pid, _, call = line.partition(" ")
        call = call.lstrip()  # strace pads a short pid
        if pid != root:
            continue
        if call.startswith(("clone(", "clone3(", "fork(", "vfork(")):
            count += 1
        if i and call.startswith("execve(") and "/wrappers/" not in call.split(",")[0]:
            break
    assert count, f"the wrapper forked nothing: rc {run.returncode}, {run.stderr[-300:]}"
    return count


def _env(dirs, **extra):
    env = jobserver_peak.clean_env([WRAPPERS, *dirs])
    for name in [n for n in env if n.startswith(("BGA_", "BST_TRACE_")) or n in ("LD_PRELOAD", "MAKE", "MAKEFLAGS")]:
        env.pop(name)  # a wrapper another test left running in this worker's environment exits at once
    env.update(extra)
    return env


@pytest.mark.parametrize("shell", SHELLS)
def test_a_wrapped_make_with_no_fifo_auth_forks_five_times(traced, shell, tmp_path, make_dirs):
    """Main forked six times: the blank set was built by a command substitution before the fifo check."""
    env = _env([make_dirs["4.3"]], MAKEFLAGS="")
    (tmp_path / "Makefile").write_text("all: ; @:\n")
    assert forks(shell, env, ["-j4"], tmp_path) == 5


@pytest.mark.parametrize("shell", SHELLS)
@pytest.mark.parametrize(("version", "expected"), [("4.3", 9), ("4.4.1", 7)])
def test_a_fifo_auth_forks_as_it_did(traced, shell, version, expected, tmp_path, make_dirs, helper):
    """The fifo->pair path: 4.3 rewrites to a pair (9 forks), 4.4.1 reads the fifo itself (7); neither rose."""
    fifo = tmp_path / "pool"
    os.mkfifo(fifo)
    hold = os.open(fifo, os.O_RDWR)
    os.write(hold, b"+++")
    try:
        env = _env([make_dirs[version]], MAKEFLAGS=f" --jobserver-auth=fifo:{fifo}", BGA_TOKEN=helper)
        (tmp_path / "Makefile").write_text("all: ; @:\n")
        assert forks(shell, env, [], tmp_path) == expected
    finally:
        os.close(hold)


@pytest.mark.parametrize("shell", SHELLS)
@pytest.mark.parametrize("args", [["-j8"], []], ids=["-j8", "no -j"])
def test_an_unset_makeflags_does_not_stop_the_wrapper(shell, args, tmp_path):
    """`: "${MAKEFLAGS:=}"` at the top: no later `$MAKEFLAGS` stops the wrapper under `set -u` (main: rc 2 and rc 1)."""
    stub = tmp_path / "bin" / "make"
    stub.parent.mkdir()
    stub.write_text("#!/bin/sh\nexit 0\n")
    stub.chmod(0o755)
    env = _env([stub.parent])
    proc = subprocess.run([shell, str(WRAPPERS / "make"), *args], env=env, capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr


# 24 values of MAKEFLAGS: heads, heads with a tail, runs of blanks, a `--` that is not a word.
TAB = "\t"
VALUES = {
    "empty": "",
    "one flag": "-k",
    "j and auth": "-j4 --jobserver-auth=3,4",
    "fifo auth": "--jobserver-auth=fifo:/tmp/p",
    "leading blanks": "   -k  -w",
    "trailing blanks": "-k -w   ",
    "tail": "-k -- V=1",
    "tail with a space": "-k -- V=x\\ y",
    "tail with a dash": "-k -- V=-- W=2",
    "two blanks before": "-k  -- V=1",
    "two blanks after": "-k --  V=1",
    "three blanks": "-k   --   V=1 W=2",
    "dashes in the head": "-k --warn-undefined-variables -- V=1",
    "glob in the head": "-k *.c -- V=1",
    "glob in the tail": "-k -- V=*.c",
    "no tail but a word": "-k --x",
    "separator last": "-k --",
    "separator first": "-- V=1",
    "long head": " ".join(f"-W{i}" for i in range(50)) + " -- V=1",
    "repeated word": "-k -k -k -- -k",
    "tab before": f"-k{TAB}-- V=1",
    "tab after": f"-k --{TAB}V=1",
    "newline before": "-k\n-- V=1",
    "newline after": "-k --\nV=1 W=2",
}
DIFFERS = {"tab before", "newline before", "newline after"}


def _split_script(value):
    return f"""bga_tool=make; set -eu
. "{COMMON}"
MAKEFLAGS=$1
bga_mf_split; h=$bga_hd t=$bga_tl
bga_m=" $MAKEFLAGS"; rb=$(printf ' \\t\\n.'); rb=${{rb%.}}
rh="$bga_m " && rh=${{rh%%[$rb]--[$rb]*}}; [ "$rh" != "$bga_m " ] || rh=$bga_m; rt=${{bga_m#"$rh"}}
[ "$h" = "$rh" ] && [ "$t" = "$rt" ] && echo SAME || echo DIFF
"""


@pytest.mark.parametrize("shell", SHELLS)
@pytest.mark.parametrize("name", list(VALUES))
def test_the_split_is_mains_head_and_tail(shell, name):
    """`bga_mf_split` against main's formula (`${m%%[bl]--[bl]*}`, `${m#"$hd"}`) over its own literal blanks (space, tab,
    newline, not `bga_blanks`'): the same, bar `DIFFERS`."""
    out = subprocess.run(
        [shell, "-c", _split_script(VALUES[name]), "x", VALUES[name]], capture_output=True, text=True, timeout=60
    )
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == ("DIFF" if name in DIFFERS else "SAME"), (name, out.stdout)
