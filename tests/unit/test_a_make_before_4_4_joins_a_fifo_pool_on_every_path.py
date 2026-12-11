"""UX-1799: the make wrapper hands a make that reads `fifo:` (4.4.1) the FIFO and an older one (4.2.1, the host's 4.3)
the same FIFO as an fd pair on every path the wrapper execs make on: no -j, a bare -j, -j1 and SUBPOOL=off, with and
without `--` in MAKEFLAGS; the relay's own path keeps its pair and leaks no FIFO fd. Under a pool of 4 each make
finishes, runs every job, peaks inside the pool and gives the vault its 3 tokens back. `bga_fifo_pair` alone: the
highest free fd, every other auth word gone, the variables past ` -- ` byte for byte.

UX-1856, the residual no wrapper sees: under `jsgate.so` an absolute 4.3 or 4.2.1 below a loader-run 4.4.1 on `fifo:`
runs all 36 jobs at a peak inside the pool and above 1, and the 4.4.1's plain recipe keeps `fifo:`. A width on make's
own argv (`-kj4`, `--jobs 4`, a bare `-j`) leaves the auth alone and no FIFO fd reaches a plain recipe; `-l4`, `--eval`
and an argv `MAKEFLAGS=-j8` are no width and still rewrite. An argv past the gate's read, or no /proc, is a width.
The pair's fd is open across exec: a 4.2.1 `+$(MAKE)` sub-make finds it; with 900-903 inherited it is 904. A
compiled stand-in prints what the scan decided where make would refuse the word (`--jo=4`); one without GNU make
4.2's strings keeps `fifo:` and no inheritable fd 900. A 4.3 that remakes its makefile under `MAKEFLAGS += -j8` stays inside."""

import os
import pathlib
import subprocess

import pytest

from tests import jobserver_peak
from tests.unit import test_a_makes_own_width_is_a_ceiling_inside_the_pool as ceiling
from tests.unit.test_a_fallback_that_cannot_relay_keeps_make_inside_the_pool import (  # noqa: F401
    NO_PROC,
    helper,
    needs_no_proc,
    real_make,
)
from tests.unit.test_a_make_that_mints_its_own_pool_is_fed_from_ours import gate  # noqa: F401
from tools import nix_store_fetch
from tools.native_trace import prebuilt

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


#: UX-1856: an absolute make the 4.4.1 parent runs past every wrapper; `host` is /usr/bin/make 4.3.
ABSOLUTE = {
    "4.3": lambda: "/usr/bin/make",
    "4.2.1": lambda: jobserver_peak.pinned_make(nix_store_fetch.PINS["x86_64"]["paths"]["make-4.2"]["store_path"]),
}
# The fds a plain recipe holds at 900 and above (the rewrite's pair, had make not parsed it), each with its target and
# open flags; then every fd it holds, so make's lifeline (UX-1910) is told from the pool by identity.
HELD = (
    'for n in {900..999}; do { : <&$$n; } 2>/dev/null && echo "$$n $$(readlink /proc/self/fd/$$n)'
    " $$(awk '/^flags/{print $$2}' /proc/self/fdinfo/$$n)\"; done; ls -l /proc/self/fd > fds 2>/dev/null"
)


def _held(tmp_path):
    """The fds at 900 and above a plain recipe holds, less at most one: make's lifeline L, the gate's one inheritable
    fd (UX-1910, accepted by the owner), a write-only pipe no fd below 900 holds. Never the pool's FIFO or its pair."""
    held = [line.split() for line in (tmp_path / "held").read_text().splitlines()]
    fds = (tmp_path / "fds").read_text().splitlines() if (tmp_path / "fds").exists() else []
    low = {x.split(" -> ")[1] for x in fds if " -> " in x and int(x.split(" -> ")[0].split()[-1]) < 900}
    lives = [h for h in held if len(h) == 3 and h[1].startswith("pipe:[") and int(h[2], 8) & 3 == 1 and h[1] not in low]
    return [h[0] for h in held if h not in lives[:1]]


def _vault(tmp_path):
    """A FIFO holding 3 tokens, held open by the test: a make opening it blocks on nobody otherwise."""
    os.mkfifo(tmp_path / "vault")
    fd = os.open(tmp_path / "vault", os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, ceiling.SEED)
    return fd


def _gated(tmp_path, helper, gate):  # noqa: F811
    env = jobserver_peak.clean_env([])
    env.update(MAKEFLAGS=f" --jobserver-auth=fifo:{tmp_path / 'vault'}", BGA_TOKEN=helper, LD_PRELOAD=gate)
    return env


@pytest.mark.parametrize("child", sorted(ABSOLUTE))
def test_an_absolute_make_before_4_4_below_a_gated_4_4_joins_the_fifo_pool(tmp_path, helper, gate, child):  # noqa: F811
    inner = tmp_path / "inner.mk"
    inner.write_text(
        "J := $(shell seq 1 36)\nall: $(addprefix j,$(J))\nj%:\n"
        f'\t@echo "$$(date +%s.%N) +1" >> {tmp_path}/log; sleep 0.05; echo "$$(date +%s.%N) -1" >> {tmp_path}/log\n'
    )
    (tmp_path / "outer.mk").write_text(
        f'all:\n\t@echo "$$MAKEFLAGS" > {tmp_path}/parent; {ABSOLUTE[child]()} -s -f {inner}\n'
    )
    fd = _vault(tmp_path)
    try:
        proc = subprocess.run(
            [jobserver_peak.client("make"), "-s", "-f", tmp_path / "outer.mk"],
            cwd=tmp_path,
            env=_gated(tmp_path, helper, gate),
            capture_output=True,
            text=True,
            timeout=120,
        )
        vault = os.read(fd, 64)
    finally:
        os.close(fd)
    assert proc.returncode == 0, proc.stderr
    peak, widths, running = jobserver_peak.peak(tmp_path / "log")
    assert len(widths) == 36 and running == 0 and 1 < peak <= 4, (peak, len(widths), proc.stderr)
    assert "fifo:" in (tmp_path / "parent").read_text(), "the loader-run 4.4.1 was rewritten to a pair"
    assert len(vault) == len(ceiling.SEED), vault


#: argv: a width make 4.3 and 4.2.1 skip the auth on (left `fifo:`), or a word they parse it past (rewritten): rc 0 both.
ARGV = {
    "-j1": ["-j1"],
    "-j4": ["-j4"],
    "-kj4": ["-kj4"],
    "-sj4": ["-sj4"],
    "--jobs=4": ["--jobs=4"],
    "--jobs 4": ["--jobs", "4"],
    "bare -j": ["-j"],
    "-l4": ["-l4"],
    "--eval": ["--eval=E:=1"],
    "MAKEFLAGS=-j8": ["MAKEFLAGS=-j8"],
    "past the read": [f"g{i:05d}" + "x" * 44 for i in range(3000)] + ["-j4"],
    "-l -j4": ["-l", "-j4"],
    "-f E -j4": ["-f", "E", "-j4"],
    "-I D -j4": ["-I", "D", "-j4"],
    "-I -j4": ["-I", "-j4"],
    "--include-dir -j4": ["--include-dir", "-j4"],
    "-- -j4": ["--", "-j4"],
}


def _plain(tmp_path, make, argv, helper, gate, wrap=(), fds=()):  # noqa: F811
    (tmp_path / "E").write_text("")
    (tmp_path / "M").write_text(
        f'SHELL := /bin/bash\nall:\n\t@echo "$$MAKEFLAGS" > flags; {{ {HELD}; true; }} > held\n%:: ; @:\n'
    )
    fd = _vault(tmp_path)
    try:
        cmd = [*wrap, make, "-s", "-f", "M", "all", *argv]
        env = _gated(tmp_path, helper, gate)
        return subprocess.run(cmd, cwd=tmp_path, env=env, capture_output=True, text=True, pass_fds=fds)
    finally:
        os.close(fd)


@pytest.mark.parametrize("child", sorted(ABSOLUTE))
@pytest.mark.parametrize("case", sorted(ARGV))
def test_a_width_on_argv_keeps_fifo_and_any_other_word_takes_the_pair(tmp_path, helper, gate, case, child):  # noqa: F811
    proc = _plain(tmp_path, ABSOLUTE[child](), ARGV[case], helper, gate)
    assert proc.returncode == 0, proc.stderr  # a make that parses `fifo:` stops on it: rc 2
    held = _held(tmp_path)
    assert held == [], f"a plain recipe holds the rewrite's fd {held!r}: {(tmp_path / 'flags').read_text()}"


@needs_no_proc
def test_with_no_proc_the_argv_is_unread_and_read_as_a_width(tmp_path, helper, gate):  # noqa: F811
    wrap = [*NO_PROC, "sh", "-c", 'umount -l /proc && exec "$@"', "sh"]
    proc = _plain(tmp_path, "/usr/bin/make", ["-kj4"], helper, gate, wrap)
    assert proc.returncode == 0 and _held(tmp_path) == [], proc.stderr
    assert "fifo:" not in pathlib.Path(tmp_path / "flags").read_text()  # make's own -j4 pool, the auth unread


def test_the_rewrites_fd_reaches_a_sub_make_4_2_1_runs(tmp_path, helper, gate):  # noqa: F811
    (tmp_path / "S").write_text("all: a b\na b: ; @:\n")
    (tmp_path / "M").write_text("all:\n\t+@$(MAKE) -s -f S\n")
    fd = _vault(tmp_path)
    try:
        make = ABSOLUTE["4.2.1"]()
        env = _gated(tmp_path, helper, gate)
        proc = subprocess.run([make, "-s", "-f", "M"], cwd=tmp_path, env=env, capture_output=True, text=True)
    finally:
        os.close(fd)
    assert proc.returncode == 0 and "jobserver unavailable" not in proc.stderr, proc.stderr


@pytest.mark.parametrize("child", sorted(ABSOLUTE))
def test_the_pair_takes_the_first_free_fd_past_the_inherited_ones(tmp_path, helper, gate, child):  # noqa: F811
    null = os.open(os.devnull, os.O_RDONLY)
    fds = tuple(range(900, 904))
    try:
        for n in fds:
            os.dup2(null, n, inheritable=False)
        proc = _plain(tmp_path, ABSOLUTE[child](), [], helper, gate, fds=fds)
    finally:
        for n in (null, *fds):
            os.close(n)
    assert proc.returncode == 0, proc.stderr
    assert "--jobserver-auth=904,904" in (tmp_path / "flags").read_text(), proc.stderr
    assert _held(tmp_path) == [str(n) for n in fds], "the pair reached a plain recipe"


#: (argv word, the stand-in's strings, whether `fifo:` is kept): GNU make 4.2-4.3 by its strings, or left alone.
STAND_IN = {
    "--jo=4": ("--jo=4", "GNU Make jobserver-auth", True),
    "--jobs=4": ("--jobs=4", "GNU Make jobserver-auth", True),
    "--eval": ("--eval", "GNU Make jobserver-auth", False),
    "-ej4": ("-ej4", "GNU Make jobserver-auth", True),
    "not GNU": ("x", "", True),
    "make 4.1": ("x", "GNU Make jobserver-fds", True),
}


@pytest.mark.parametrize("case", sorted(STAND_IN))
def test_a_stand_in_make_shows_the_scan_in_its_own_environment(tmp_path, helper, gate, case):  # noqa: F811
    """make refuses an ambiguous `--jo`, so only a stand-in that prints its MAKEFLAGS shows the scan's doubt; one
    without GNU make 4.2's strings (env copied as `make`, 4.1 reading only `--jobserver-fds`) never gets the pair."""
    word, marks, kept = STAND_IN[case]
    cc, reason = prebuilt.compiler()
    assert cc, reason
    (tmp_path / "s.c").write_text(
        "#include <fcntl.h>\n#include <stdio.h>\n#include <stdlib.h>\n"
        f'const char *volatile id = "{marks}";\n'
        'int main(void){printf("%s %s|%d\\n", id, getenv("MAKEFLAGS"), fcntl(900, F_GETFD));}\n'
    )
    built = subprocess.run([*cc, "-o", tmp_path / "make", tmp_path / "s.c"], capture_output=True, text=True)
    assert built.returncode == 0, built.stderr
    fd = _vault(tmp_path)
    try:
        cmd = [tmp_path / "make", word, "x"]
        out = subprocess.run(cmd, env=_gated(tmp_path, helper, gate), capture_output=True, text=True).stdout
    finally:
        os.close(fd)
    assert ("fifo:" in out) == kept and ("900,900" in out) != kept and out.endswith("|0\n") != kept, out


def test_a_remade_makefile_under_a_forced_width_stays_inside_the_pool(tmp_path, helper, gate):  # noqa: F811
    """Code pass 1: 4.3 closes the pair's 900 on its reset and re-execs with `900,900` still in MAKEFLAGS; the gate's
    vault must not land on 900 in image 2, where make would parse it and close it."""
    log, names = tmp_path / "log", " ".join(f"t{i}" for i in range(8))
    job = f'echo "$$(date +%s.%N) +1" >> {log}; sleep 0.3; echo "$$(date +%s.%N) -1" >> {log}'
    (tmp_path / "Makefile").write_text(
        f"include inc.mk\nall: {names}\n{names}: ; @{job}\ninc.mk: ; @echo 'X := 1' > $@\n.PHONY: all {names}\n"
    )
    (tmp_path / "GNUmakefile").write_text("MAKEFLAGS += -j8\ninclude Makefile\n")
    fd = _vault(tmp_path)
    try:
        env = _gated(tmp_path, helper, gate)
        proc = subprocess.run(["/usr/bin/make"], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120)
        vault = os.read(fd, 64)
    finally:
        os.close(fd)
    peak, widths, running = jobserver_peak.peak(log)
    assert proc.returncode == 0 and len(widths) == 8 and running == 0, proc.stderr
    assert peak <= 4, f"peak {peak} under a pool of 4: {proc.stderr}"
    assert len(vault) == len(ceiling.SEED), vault
