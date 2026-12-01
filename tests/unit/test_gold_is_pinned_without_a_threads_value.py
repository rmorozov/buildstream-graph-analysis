"""UX-1487 (PR #361): gold's `--threads` is a boolean, so `--threads=1` is a
usage error. The wrapper pins gold with `--no-threads` when serial and
`--threads --thread-count=W` when pooled; a recipe's own gold width flags
are dropped. The link tests run the host's real `ld.gold`.
"""

import shutil
import subprocess

import pytest

from tests import jobserver_peak

WRAPPERS = jobserver_peak.WRAPPERS
GOLD = shutil.which("ld.gold")
NO_GOLD = "GNU gold is not installed on the host"
START = 'void _start(void){ asm volatile("mov $60,%eax\\n mov $7,%edi\\n syscall"); }\n'

pytestmark = [
    pytest.mark.skipif(GOLD is None, reason=NO_GOLD),
    pytest.mark.skipif(not (shutil.which("cc") or shutil.which("gcc")), reason="no C compiler on PATH"),
    pytest.mark.timeout(240),
]


def _run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=200, **kw)


def _stage(tmp_path):
    """An object to link, and a `bin/ld.gold` that logs its argv then runs the real gold."""
    src = tmp_path / "a.c"
    src.write_text(START)
    done = _run([shutil.which("cc") or "gcc", "-c", "-ffreestanding", str(src), "-o", str(tmp_path / "a.o")])
    assert done.returncode == 0, done.stderr
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    argv = tmp_path / "argv.log"
    shim = bin_dir / "ld.gold"
    shim.write_text(
        f'#!/bin/sh\ncase "$1" in --help|--version) exec "{GOLD}" "$@" ;; esac\necho "$*" >> "{argv}"\nexec "{GOLD}" "$@"\n'
    )
    shim.chmod(0o755)
    return bin_dir, argv


def _serial_env(bin_dir):
    return {**jobserver_peak.clean_env([WRAPPERS, bin_dir]), "MAKELEVEL": "1", "MAKEFLAGS": "-j1"}


def test_a_real_gold_link_under_make_j1_links(tmp_path):
    bin_dir, argv = _stage(tmp_path)
    done = _run(["ld.gold", "-o", "out", "-e", "_start", "a.o"], cwd=tmp_path, env=_serial_env(bin_dir))
    assert done.returncode == 0, done.stderr
    assert (tmp_path / "out").is_file()
    assert argv.read_text().split("\n")[:-1] == ["-o out -e _start a.o --no-threads"]
    assert _run([str(tmp_path / "out")]).returncode == 7


@pytest.mark.parametrize(
    "given", ["--threads", "--no-threads", "--thread-count=64", "--thread-count 64", "--threads --thread-count=64"]
)
def test_a_recipes_own_gold_width_does_not_beat_the_serial_pin(tmp_path, given):
    bin_dir, argv = _stage(tmp_path)
    done = _run(["ld.gold", *given.split(), "-o", "out", "-e", "_start", "a.o"], cwd=tmp_path, env=_serial_env(bin_dir))
    assert done.returncode == 0, done.stderr
    assert argv.read_text().split("\n")[:-1] == ["-o out -e _start a.o --no-threads"]


def test_a_real_gold_link_in_a_pool_never_gets_threads_equals_n(tmp_path):
    """make 4.4 -j3 on a pipe: gold gets `--threads --thread-count=W` (or `--no-threads` at W=1), links, and no `--threads=N`."""
    bin_dir, argv = _stage(tmp_path)
    (tmp_path / "Makefile").write_text("all:\n\t+ld.gold --thread-count 64 -o out -e _start a.o\n")
    env = jobserver_peak.clean_env([WRAPPERS, bin_dir])
    make = str(jobserver_peak.client("make"))
    done = _run([make, "-j3", "--jobserver-style=pipe", "-C", str(tmp_path)], env=env)
    assert done.returncode == 0, done.stderr
    assert (tmp_path / "out").is_file()
    (line,) = argv.read_text().split("\n")[:-1]
    assert line in {"-o out -e _start a.o --no-threads"} | {
        f"-o out -e _start a.o --threads --thread-count={w}" for w in (2, 3)
    }, line
    assert "--threads=" not in line


def test_a_real_gold_link_past_a_double_dash_keeps_its_width_an_option(tmp_path):
    """Past `--` gold reads only files (UX-1487 review 2): the width goes before it, or gold opens `--no-threads`."""
    bin_dir, argv = _stage(tmp_path)
    done = _run(["ld.gold", "-o", "out", "-e", "_start", "--", "a.o"], cwd=tmp_path, env=_serial_env(bin_dir))
    assert done.returncode == 0, done.stderr
    assert argv.read_text().split("\n")[:-1] == ["-o out -e _start --no-threads -- a.o"]
    assert _run([str(tmp_path / "out")]).returncode == 7


@pytest.mark.parametrize("name", ["--threads=8", "--no-threads", "--thread-count"])
def test_a_file_named_like_a_width_past_a_double_dash_is_linked(tmp_path, name):
    """Review 3: past `--` gold reads only files, so the wrapper must not drop one named like its option."""
    bin_dir, argv = _stage(tmp_path)
    (tmp_path / "a.o").rename(tmp_path / name)
    done = _run(["ld.gold", "-o", "out", "-e", "_start", "--", name], cwd=tmp_path, env=_serial_env(bin_dir))
    assert done.returncode == 0, done.stderr
    assert argv.read_text().split("\n")[:-1] == [f"-o out -e _start --no-threads -- {name}"]
    assert _run([str(tmp_path / "out")]).returncode == 7
