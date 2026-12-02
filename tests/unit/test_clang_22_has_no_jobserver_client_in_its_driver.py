"""UX-1522: clang 22's driver reads no jobserver. Under make 4.4's `fifo:` pool a compile
calls `--offload-jobs=jobserver` unused; on an offload link the driver hands it to
clang-linker-wrapper as `--wrapper-jobs=jobserver` and to nothing else (LLVM's Jobserver.cpp
runs there, for device links only); `-flto-jobs=jobserver` is refused, and `-flto=jobserver`
is GCC's spelling for full LTO. Canary: it reds when a pin's driver takes the pool itself,
and the row to revisit is UX-1522. A compile is one job, so make's own slots bound it.
"""

import subprocess

import pytest

from tests import jobserver_peak

pytestmark = pytest.mark.timeout(180)
SOURCE = "int f(int x) { return x + 1; }\n"
UNUSED = "argument unused during compilation: '--offload-jobs=jobserver'"


def _clang(tmp_path, *argv, env=None):
    (tmp_path / "m.c").write_text(SOURCE)
    cmd = [jobserver_peak.client("clang"), *argv]
    return subprocess.run(cmd, cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120)


def test_a_compile_in_a_fifo_pool_leaves_offload_jobs_unused(tmp_path):
    log = tmp_path / "stderr.log"
    log.write_text("")
    clang = jobserver_peak.client("clang")
    recipe = f"{clang} --offload-jobs=jobserver -ffreestanding -c m.c -o m.o 2>> {log}"
    (tmp_path / "m.c").write_text(SOURCE)
    (tmp_path / "Makefile").write_text(f"all:\n\t+{recipe}\n")
    make = [jobserver_peak.client("make"), "-j3", "--jobserver-style=fifo", "-C", str(tmp_path)]
    done = subprocess.run(make, env=jobserver_peak.clean_env([]), capture_output=True, text=True, timeout=120)
    assert done.returncode == 0 and (tmp_path / "m.o").exists(), done.stderr
    assert UNUSED in log.read_text(), log.read_text()


def test_only_the_linker_wrapper_is_handed_the_jobserver(tmp_path):
    hip = ["-###", "--offload-jobs=jobserver", "-x", "hip", "--offload-arch=gfx906", "--offload-new-driver"]
    done = _clang(tmp_path, *hip, "-nogpulib", "-nogpuinc", "m.c")
    jobs = [line for line in done.stderr.splitlines() if "jobserver" in line]
    assert jobs, done.stderr
    assert all(line.lstrip().startswith('"clang-linker-wrapper"') for line in jobs), jobs
    assert all(line.rstrip().endswith('"--wrapper-jobs=jobserver"') for line in jobs), jobs


def test_the_lto_spellings_reach_no_jobserver(tmp_path):
    refused = _clang(tmp_path, "-###", "-flto=thin", "-flto-jobs=jobserver", "-fuse-ld=lld", "m.c")
    assert "invalid integral value 'jobserver' in '-flto-jobs=jobserver'" in refused.stderr, refused.stderr
    full = _clang(tmp_path, "-###", "-flto=jobserver", "-c", "m.c")
    assert '"-flto=full"' in full.stderr and "jobserver" not in full.stderr.replace("-flto=jobserver", ""), full.stderr
