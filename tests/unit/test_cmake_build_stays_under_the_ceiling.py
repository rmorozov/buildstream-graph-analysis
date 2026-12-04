"""UX-1522: `cmake --build` (4.1.2) under make 4.4 -jN runs its generator's build tool -
a sub-make (Unix Makefiles) or ninja 1.13.1 (Ninja, `fifo:` only) - and that tool takes
its jobs from make's pool: twelve one-wide custom commands never pass -jN at once, run at
least two wide, and every one ends. Nothing is wrapped. The pinned cmake finds its
modules at `<its dir>/../share`, so it runs from a prefix holding the shim and the pin's share.
"""

import shutil
import subprocess

import pytest

from tests import jobserver_peak
from tools import compat_clients

pytestmark = pytest.mark.timeout(180)
EDGES = 12
LISTS = (
    "cmake_minimum_required(VERSION 3.20)\nproject(p LANGUAGES NONE)\n"
    "foreach(i RANGE 11)\n  add_custom_command(OUTPUT o${i} COMMAND fakecc COMMAND touch o${i})\n"
    "  list(APPEND outs o${i})\nendforeach()\nadd_custom_target(edges ALL DEPENDS ${outs})\n"
)


def _cmake(prefix):
    """`<prefix>/bin/cmake` (the shim, argv0 its own path) beside `<prefix>/share` (the pin's)."""
    shim = jobserver_peak.client("cmake")
    store = compat_clients.pins()["cmake"][0]
    (prefix / "bin").mkdir(parents=True)
    shutil.copy(shim, prefix / "bin/cmake")
    tree = compat_clients._paths(compat_clients.default_dir(), "cmake")[0]
    (prefix / "share").symlink_to(tree + store + "/share")
    return str(prefix / "bin/cmake")


def _build(tmp_path, generator, program, jobs, style):
    bin_dir, log, src = tmp_path / "bin", tmp_path / "widths.log", tmp_path / "src"
    jobserver_peak.fake_tool(bin_dir, "fakecc", log)
    src.mkdir()
    (src / "CMakeLists.txt").write_text(LISTS)
    cmake = _cmake(tmp_path / "cmake")
    env = jobserver_peak.clean_env([bin_dir])
    for name in ("CMAKE_BUILD_PARALLEL_LEVEL", "CMAKE_GENERATOR", "CMAKE_MAKE_PROGRAM"):
        env.pop(name, None)
    configure = [cmake, "-S", str(src), "-B", str(tmp_path / "build"), "-G", generator]
    done = subprocess.run(
        [*configure, f"-DCMAKE_MAKE_PROGRAM={program}"], env=env, capture_output=True, text=True, timeout=110
    )
    assert done.returncode == 0, done.stderr + done.stdout
    top, widths, running = jobserver_peak.under_make(tmp_path, f"{cmake} --build build", jobs, env, log, style)
    assert running == 0 and len(widths) == EDGES, f"{len(widths)} of {EDGES} commands ran, {running} unfinished"
    assert 2 <= top <= jobs, f"{top} at once under -j{jobs} ({generator}, {style}): over the ceiling, or never pooled"


@pytest.mark.parametrize("style", ["fifo", "pipe"])
@pytest.mark.parametrize("jobs", [2, 3])
def test_unix_makefiles_takes_its_jobs_from_the_pool(tmp_path, jobs, style):
    _build(tmp_path, "Unix Makefiles", jobserver_peak.client("make"), jobs, style)


@pytest.mark.parametrize("jobs", [2, 3])
def test_ninja_takes_its_jobs_from_a_fifo_pool(tmp_path, jobs):
    _build(tmp_path, "Ninja", jobserver_peak.client("ninja"), jobs, "fifo")
