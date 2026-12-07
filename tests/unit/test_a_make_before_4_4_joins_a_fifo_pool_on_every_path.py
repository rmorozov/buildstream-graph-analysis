"""UX-1799: the make wrapper hands a make that reads `fifo:` (4.4.1) the FIFO and an older one (4.2.1, the host's 4.3)
the same FIFO as an fd pair on every path the wrapper execs make on: no -j, a bare -j, -j1 and SUBPOOL=off, with and
without `--` in MAKEFLAGS; the relay's own path keeps its pair and leaks no FIFO fd. Under a pool of 4 each make
finishes, runs every job, peaks inside the pool and gives the vault its 3 tokens back. `bga_fifo_pair` alone: the
highest free fd, every other auth word gone, the variables past ` -- ` byte for byte."""

import os
import subprocess

import pytest

from tests import jobserver_peak
from tests.unit import test_a_makes_own_width_is_a_ceiling_inside_the_pool as ceiling
from tests.unit.test_a_fallback_that_cannot_relay_keeps_make_inside_the_pool import helper, real_make  # noqa: F401

pytestmark = pytest.mark.timeout(300)
JOBS = 8
TAILS = {"no vars": "", "vars": " -- V=x\\ y", "tab vars": " --\tV=x\\ y", "tab auth": ""}
#: (argv, SUBPOOL, whether the jobs may overlap): each a path that execs make without the relay.
PATHS = {
    "no -j": (["make"], None, True),
    "bare -j": (["make", "-j"], None, True),
    "-j1": (["make", "-j1"], None, False),
    "off": (["make"], "off", True),
    "relay": (["make", "-j8"], None, True),
}


def _reads_fifo(make_dir):
    return "jobserver-style" in subprocess.run([make_dir / "make", "--help"], capture_output=True, text=True).stdout


@pytest.mark.parametrize("tail", sorted(TAILS))
@pytest.mark.parametrize("path", sorted(PATHS))
def test_a_make_joins_the_fifo_pool_whatever_its_version(tmp_path, helper, real_make, path, tail):  # noqa: F811
    argv, mode, overlaps = PATHS[path]
    work = tmp_path / "work"
    work.mkdir()
    names = " ".join(f"t{i}" for i in range(JOBS))
    (work / "Makefile").write_text(
        f'all: {names}\n\t+@echo "$$MAKEFLAGS" > ../flags\n\t@ls -l /proc/self/fd/ > ../fds\n'
        f"{names}:\n\tjob\n.PHONY: all {names}\n"
    )
    fd, auth, _ = ceiling._pool(tmp_path, "fifo")
    env = ceiling._env(
        tmp_path,
        helper,
        real_make[0],
        auth,
        mode,
        flags=("\t" if tail == "tab auth" else " ") + "--jobserver-auth={auth}" + TAILS[tail],
    )
    jobserver_peak.fake_tool(tmp_path / "bin", "job", tmp_path / "widths.log", sleep=0.6)
    try:
        proc = subprocess.run(argv, cwd=work, env=env, capture_output=True, text=True, timeout=120)
        vault = os.read(fd, 64)
    finally:
        os.close(fd)
    assert proc.returncode == 0, proc.stderr
    peak, widths, running = jobserver_peak.peak(tmp_path / "widths.log")
    assert running == 0 and len(widths) == JOBS, proc.stderr
    assert len(vault) == len(ceiling.SEED), f"the vault holds {vault!r}: {proc.stderr}"
    assert (2 <= peak <= 4) if overlaps else peak == 1, f"{peak} at once under a pool of 4: {proc.stderr}"
    assert "vault" not in (tmp_path / "fds").read_text(), "a plain recipe line holds the FIFO"
    flags = (tmp_path / "flags").read_text()
    if path not in ("-j1", "relay"):
        assert ("fifo:" in flags) == _reads_fifo(real_make[0]), flags
    assert ("V=x\\ y" in flags) == bool(TAILS[tail]), flags


#: (MAKEFLAGS, the last auth word, a caller's open fds, cwd files) -> MAKEFLAGS after, the fd opened on the FIFO.
UNIT = {
    "fd 9 free": (
        "-k --jobserver-auth=fifo:{v} -- A=--jobserver-auth=x",
        "fifo:{v}",
        "",
        [],
        "-k --jobserver-auth=9,9 -- A=--jobserver-auth=x",
        9,
    ),
    "fd 9 the caller's": ("-k --jobserver-auth=fifo:{v}", "fifo:{v}", "9</dev/null", [], "-k --jobserver-auth=8,8", 8),
    "an earlier pair": ("--jobserver-fds=3,4 --jobserver-auth=fifo:{v}", "fifo:{v}", "", [], "--jobserver-auth=9,9", 9),
    "a pair after": ("--jobserver-auth=fifo:{v} --jobserver-fds=3,4", "3,4", "", [], "--jobserver-fds=3,4", None),
    "tab and newline": (
        "-k --jobserver-auth=fifo:{v} -- V=a\tb N=x\ny",
        "fifo:{v}",
        "",
        [],
        "-k --jobserver-auth=9,9 -- V=a\tb N=x\ny",
        9,
    ),
    "a tab before --": (
        "-k --jobserver-auth=fifo:{v} --\tV=x",
        "fifo:{v}",
        "",
        [],
        "-k --jobserver-auth=9,9 --\tV=x",
        9,
    ),
    "a tab before the auth": ("-k\t--jobserver-auth=fifo:{v}", "fifo:{v}", "", [], "-k --jobserver-auth=9,9", 9),
    "a newline after --": (
        "-k --jobserver-auth=fifo:{v} --\nV=x",
        "fifo:{v}",
        "",
        [],
        "-k --jobserver-auth=9,9 --\nV=x",
        9,
    ),
    "a glob": ("-I* --jobserver-auth=fifo:{v}", "fifo:{v}", "", ["-Iab"], "-I* --jobserver-auth=9,9", 9),
    "no FIFO": ("--jobserver-auth=fifo:{f}", "fifo:{f}", "", [], "--jobserver-auth=fifo:{f}", None),
    "only variables": (" -- --jobserver-auth=fifo:{v}", "", "", [], " -- --jobserver-auth=fifo:{v}", None),
}


@pytest.mark.parametrize("noglob", [False, True])
@pytest.mark.parametrize("shell", ["sh", "bash"])
@pytest.mark.parametrize("case", sorted(UNIT))
def test_the_pair_takes_a_free_fd_and_leaves_every_other_word(tmp_path, case, shell, noglob):
    flags, auth, opened, files, want, fd = UNIT[case]
    os.mkfifo(tmp_path / "v")
    (tmp_path / "f").write_text("")
    for name in files:
        (tmp_path / name).write_text("")
    names = {"v": tmp_path / "v", "f": tmp_path / "f"}
    script = (
        f'{"set -f; " if noglob else ""}. "{ceiling.WRAPPERS}/_common.sh"; real=/bin/true auth=$1; '
        f"exec {opened or '3</dev/null'}; bga_fifo_pair; "
        'printf "%s|%s|" "$MAKEFLAGS" "$-"; for n in 9 8; do [ -p /dev/fd/$n ] && printf %s $n; done; :'
    )
    env = dict(os.environ, MAKEFLAGS=flags.format(**names))
    out = subprocess.run(
        [shell, "-c", script, "sh", auth.format(**names)], cwd=tmp_path, env=env, capture_output=True, text=True
    )
    got, mode, fifo_fd = out.stdout.split("|")
    assert got == want.format(**names), out
    assert ("f" in mode) == noglob, f"set -f not restored: {mode}"
    assert fifo_fd == ("" if fd is None else str(fd)), out
