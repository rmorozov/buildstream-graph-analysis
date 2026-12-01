"""UX-1487 (PR #361, second review): a linker's width is the wrapper's last word.
lld and gold expand an `@response` file in place and take the last width, so
the wrapper's `--threads`/`--thinlto-jobs` go after every recipe arg (before a
`--`), `-flavor X` stays argv[1] for LLVM 22's generic `lld`, and ThinLTO's
backend jobs are bounded by the same allocation. Real-lld cases plant an
invalid width in the response file: lld validates only the last one.
"""

import subprocess
from pathlib import Path

import pytest

from tests import jobserver_peak

WRAPPERS = jobserver_peak.WRAPPERS
BAD_RSP = "--threads=0 --thinlto-jobs=jobserver\n"  # lld 22 refuses both when they are the last word
pytestmark = pytest.mark.timeout(240)


def _run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=200, **kw)


def _argv_tool(tmp_path, name):
    """A shim `name` that records its argv; `--help` exits clean."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    out = tmp_path / "argv.log"
    shim = bin_dir / name
    shim.write_text(f'#!/bin/sh\ncase "$1" in --help|--version) exit 0 ;; esac\necho "$*" >> "{out}"\n')
    shim.chmod(0o755)
    return bin_dir, out


def _real_lld(tmp_path, name):
    """The pinned lld 22 under `name`: its shim passes `$0` as argv[0], so `lld` is the generic driver."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    shim = bin_dir / name
    shim.write_text(Path(jobserver_peak.client("ld.lld")).read_text())
    shim.chmod(0o755)
    return bin_dir


def _serial_env(bin_dir):
    return {**jobserver_peak.clean_env([WRAPPERS, bin_dir]), "MAKELEVEL": "1", "MAKEFLAGS": ""}


def _pooled(tmp_path, bin_dir, recipe):
    """make 4.4 -j3 on a pipe runs `recipe` once; returns the finished process."""
    (tmp_path / "Makefile").write_text(f"all:\n\t+{recipe}\n")
    make = str(jobserver_peak.client("make"))
    return _run(
        [make, "-j3", "--jobserver-style=pipe", "-C", str(tmp_path)], env=jobserver_peak.clean_env([WRAPPERS, bin_dir])
    )


def _logged(out):
    return out.read_text().split("\n")[:-1]


def test_a_response_file_comes_before_the_serial_pin(tmp_path):
    bin_dir, out = _argv_tool(tmp_path, "ld.lld")
    done = _run(["ld.lld", "@link.rsp", "a.o"], env=_serial_env(bin_dir))
    assert done.returncode == 0, done.stderr
    assert _logged(out) == ["@link.rsp a.o --threads=1 --thinlto-jobs=1"]


def test_a_response_file_comes_before_the_pooled_width(tmp_path):
    bin_dir, out = _argv_tool(tmp_path, "ld.lld")
    done = _pooled(tmp_path, bin_dir, "ld.lld @link.rsp a.o")
    assert done.returncode == 0, done.stderr
    (line,) = _logged(out)
    assert line in {f"@link.rsp a.o --threads={w} --thinlto-jobs={w}" for w in (1, 2, 3)}, line


@pytest.mark.parametrize("path", ["serial", "pooled"])
def test_real_lld_22_takes_the_wrappers_width_over_the_response_files(tmp_path, path):
    """A `--threads=0` or `--thinlto-jobs=jobserver` lld read last is an error: the run passing proves ours was last."""
    bin_dir = _real_lld(tmp_path, "ld.lld")
    (tmp_path / "bad.rsp").write_text(BAD_RSP)
    if path == "serial":
        done = _run(["ld.lld", "-v", "@bad.rsp"], cwd=tmp_path, env=_serial_env(bin_dir))
    else:
        done = _pooled(tmp_path, bin_dir, "ld.lld -v @bad.rsp")
    assert done.returncode == 0, done.stderr
    assert "LLD 22" in done.stdout


def test_generic_lld_keeps_flavor_first(tmp_path):
    bin_dir, out = _argv_tool(tmp_path, "lld")
    done = _run(["lld", "-flavor", "gnu", "a.o"], env=_serial_env(bin_dir))
    assert done.returncode == 0, done.stderr
    assert _logged(out) == ["-flavor gnu a.o --threads=1 --thinlto-jobs=1"]


def test_real_generic_lld_22_still_sees_its_flavor(tmp_path):
    """LLVM 22's dispatcher reads `-flavor` at argv[1] only; anything before it is 'lld is a generic driver'."""
    bin_dir = _real_lld(tmp_path, "lld")
    done = _run(["lld", "-flavor", "gnu", "-v"], cwd=tmp_path, env=_serial_env(bin_dir))
    assert done.returncode == 0, done.stderr
    assert "generic driver" not in done.stderr


@pytest.mark.parametrize(
    "given",
    ["--thinlto-jobs=8", "--plugin-opt=jobs=8", "-plugin-opt=jobs=8", "-plugin-opt jobs=8", "--plugin-opt jobs=8"],
)
def test_thinlto_jobs_are_bounded_by_the_serial_pin(tmp_path, given):
    """lld sets ThinLTO jobs from `--threads`, then from `--thinlto-jobs` (or its `-plugin-opt=jobs=` alias)."""
    bin_dir, out = _argv_tool(tmp_path, "ld.lld")
    done = _run(["ld.lld", "--threads=1", *given.split(), "bitcode.o"], env=_serial_env(bin_dir))
    assert done.returncode == 0, done.stderr
    (line,) = _logged(out)
    jobs = [arg for arg in line.split() if "thinlto-jobs" in arg or "jobs=" in arg]
    assert jobs == ["--thinlto-jobs=1"], line


def test_thinlto_jobs_follow_the_pooled_width(tmp_path):
    bin_dir, out = _argv_tool(tmp_path, "ld.lld")
    done = _pooled(tmp_path, bin_dir, "ld.lld --thinlto-jobs=64 bitcode.o")
    assert done.returncode == 0, done.stderr
    (line,) = _logged(out)
    jobs = [arg for arg in line.split() if "jobs=" in arg]
    assert jobs in [[f"--thinlto-jobs={w}"] for w in (1, 2, 3)], line
    assert f"--threads={jobs[0].split('=')[1]}" in line.split(), "one allocation: as many backend jobs as threads"


@pytest.mark.parametrize(
    "given,want",
    [
        ("-plugin p.so -plugin-opt=jobs=8 a.o", "-plugin p.so a.o --no-threads -plugin-opt=jobs=1"),
        ("-plugin p.so -plugin-opt jobs=8 a.o", "-plugin p.so a.o --no-threads -plugin-opt=jobs=1"),
        ("a.o", "a.o --no-threads"),  # gold refuses a -plugin-opt with no -plugin: none is invented
        ("a.o -- b.o", "a.o --no-threads -- b.o"),  # past `--` gold reads only files
    ],
)
def test_gold_takes_its_width_last_and_bounds_a_plugins_jobs(tmp_path, given, want):
    bin_dir, out = _argv_tool(tmp_path, "ld.gold")
    done = _run(["ld.gold", *given.split()], env=_serial_env(bin_dir))
    assert done.returncode == 0, done.stderr
    assert _logged(out) == [want]
