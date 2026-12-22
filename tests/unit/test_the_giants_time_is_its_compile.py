"""UX-2501: the generated sources cost a few writes, not one a line (each crosses the sandbox's FUSE), compute what
they always did, and `heavy` builds the giant from C++ - on the generator of this checkout, not one staged earlier."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from tools import owner_reading

ROOT = Path(__file__).resolve().parents[2]
ARMS = ROOT / "examples/11-serial-giant/graviton_arms.sh"
GEN = ROOT / "examples/10-jobserver/files/gen"
CMAKE = GEN / "cmake/generate.sh"


def _generate(script, where, *args):
    """Run the generator in `where`; the write calls its shell made (`/proc/<pid>/io`)."""
    code = f'set -- {" ".join(map(str, args))}; . {script}; while read -r k v; do echo "$k $v"; done < /proc/$$/io'
    out = subprocess.run(["sh", "-c", code], cwd=where, capture_output=True, text=True, check=True, timeout=60).stdout
    return int(dict(line.split(": ") for line in out.splitlines())["syscw"])


def _expected(count, lines):
    """main()'s sum, from the arithmetic each unit writes."""
    acc = 0
    for unit in range(count):
        x = acc + unit
        for j in range(lines):
            x = x * 1664525 + 1013904223 + unit + j
        acc += x
    return acc % 2**32


@pytest.mark.parametrize("script", [CMAKE, GEN / "autotools/generate.sh"], ids=["cmake", "autotools"])
def test_a_giants_sources_cost_a_few_writes_a_unit(tmp_path, script):
    assert _generate(script, tmp_path, "giant", 32, 9800) < 32 * 20  # one a line was 313,600


@pytest.mark.parametrize("script", [CMAKE, GEN / "autotools/generate.sh"], ids=["cmake", "autotools"])
def test_the_units_compute_what_they_always_did(tmp_path, script):
    _generate(script, tmp_path, "giant", 3, 250)  # 250: a partial last block
    units = sorted(p.name for p in tmp_path.glob("*.c"))
    assert units == ["main.c", "unit_00.c", "unit_01.c", "unit_02.c"]
    subprocess.run(["cc", "-o", "giant", *units], cwd=tmp_path, check=True, timeout=60)
    got = subprocess.run([str(tmp_path / "giant")], capture_output=True, text=True, check=True).stdout
    assert int(got) == _expected(3, 250)


def test_the_cxx_units_are_cxx_at_o2(tmp_path):
    _generate(CMAKE, tmp_path, "giant", 2, 9800, "cxx")
    assert sorted(p.name for p in tmp_path.glob("unit_*")) == ["unit_00.cpp", "unit_01.cpp"]
    lists = (tmp_path / "CMakeLists.txt").read_text()
    assert "project(giant C CXX)" in lists and '"-O2"' in lists and '"*.cpp"' in lists
    subprocess.run(["g++", "-fsyntax-only", "unit_01.cpp"], cwd=tmp_path, check=True, timeout=60)


@pytest.mark.parametrize("mode, cxx", [("heavy", True), ("pairs", False)])
def test_heavy_asks_for_cxx_and_a_stale_generator_is_replaced(tmp_path, mode, cxx):
    for path in (ARMS, ROOT / "examples/own_cache.sh", CMAKE):
        copy = tmp_path / path.relative_to(ROOT)
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(path, copy)
    stale = tmp_path / "examples/11-serial-giant/files/gen/cmake/generate.sh"
    stale.parent.mkdir(parents=True)
    stale.write_text("# staged before a pull\n")
    (tmp_path / "bin").mkdir()
    bga = tmp_path / "bin/bga"
    bga.write_text('#!/bin/sh\necho "$*" >> "$SEEN"\nexit 1\n')
    bga.chmod(0o755)
    env = {**os.environ, "PATH": f"{tmp_path}/bin{os.pathsep}{os.environ['PATH']}", "PYTHONPATH": str(ROOT)}
    env.update(OUT=str(tmp_path / "out"), SEEN=str(tmp_path / "seen"))
    argv = ["sh", str(tmp_path / ARMS.relative_to(ROOT)), mode]
    subprocess.run(argv, env=env, cwd=tmp_path, capture_output=True, timeout=60)
    assert ("--option giant_work cxx build all.bst" in (tmp_path / "seen").read_text()) is cxx
    assert stale.read_text() == CMAKE.read_text()


def test_the_owners_reading_runs_heavy():
    assert owner_reading.BY_NAME["heavy"].argv[-1] == "heavy"
    assert owner_reading.BY_NAME["heavy"].arms == ("off", "auto")
