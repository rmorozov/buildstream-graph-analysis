"""UX-2501: the generated sources cost a few writes, not one a line (each crosses the sandbox's FUSE), compute what
they always did, and `heavy` builds the giant from C++ - on the generator of this checkout, not one staged earlier."""

import os
import re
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


def _run_arms(tmp_path, mode, code, cpus=None):
    """The leg on a copied tree with a `bga` that records its argv and exits `code`; returns the argvs."""
    for path in (ARMS, ROOT / "examples/own_cache.sh", CMAKE):
        copy = tmp_path / path.relative_to(ROOT)
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(path, copy)
    project = "14-two-giants" if mode == "uneven" else "11-serial-giant"
    stale = tmp_path / "examples" / project / "files/gen/cmake/generate.sh"
    stale.parent.mkdir(parents=True)
    stale.write_text("# staged before a pull\n")
    (tmp_path / "bin").mkdir()
    report = '{"process_count": 1}'
    fakes = {
        "bga": f"""echo "$*" >> "$SEEN"; for a; do case $a in *.json) echo '{report}' > "$a" ;; esac; done; exit {code}"""
    }
    if cpus:
        fakes["nproc"] = f"echo {cpus}"
    for name, body in fakes.items():
        (tmp_path / "bin" / name).write_text(f"#!/bin/sh\n{body}\n")
        (tmp_path / "bin" / name).chmod(0o755)
    env = {**os.environ, "PATH": f"{tmp_path}/bin{os.pathsep}{os.environ['PATH']}", "PYTHONPATH": str(ROOT)}
    env.update(OUT=str(tmp_path / "out"), SEEN=str(tmp_path / "seen"), REPEATS="1")
    argv = ["sh", str(tmp_path / ARMS.relative_to(ROOT)), mode]
    proc = subprocess.run(argv, env=env, cwd=tmp_path, capture_output=True, text=True, timeout=60)
    assert proc.returncode != 2, proc.stderr  # UX-2504: a missing prerequisite, by name
    assert stale.read_text() == CMAKE.read_text(), proc.stderr
    return (tmp_path / "seen").read_text().splitlines()


@pytest.mark.parametrize("mode, cxx", [("heavy", True), ("pairs", False)])
def test_heavy_asks_for_cxx_and_a_stale_generator_is_replaced(tmp_path, mode, cxx):
    assert ("--option giant_work cxx build all.bst" in _run_arms(tmp_path, mode, 1)[0]) is cxx


@pytest.mark.parametrize("cpus, pools", [(32, [8, 16, 24, 32]), (2, [1, 1, 1, 2])])
def test_width_sweeps_fixed_pools_beside_plain_make(tmp_path, cpus, pools):
    seen = _run_arms(tmp_path, "width", 0, cpus)
    assert len(seen) == 5 and all(line.endswith("--option giant_work cxx build all.bst") for line in seen)
    for line, pool in zip(seen, pools):
        assert f"--jobserver {pool} --jobserver-pool fixed " in line and "--max-jobs" not in line
    assert "--jobserver off " in seen[4] and f"bst --max-jobs {cpus} " in seen[4]


@pytest.mark.parametrize("cpus, quarter, half", [(32, 8, 16), (1, 1, 1)])
def test_uneven_sets_fixed_jobs_beside_the_pool(tmp_path, cpus, quarter, half):
    """UX-2503: three hand-picked `--max-jobs` with no jobserver, then the default pool and one held at the half."""
    seen = _run_arms(tmp_path, "uneven", 0, cpus)
    assert len(seen) == 5 and all(line.endswith("--builders 4 build uneven.bst") for line in seen)
    for line, jobs in zip(seen, (quarter, half, cpus)):
        assert "--jobserver off " in line and f"bst --max-jobs {jobs} " in line
    assert "--jobserver auto " in seen[3] and f"--jobserver {half} --jobserver-pool fixed " in seen[4]
    assert not any("--max-jobs" in line for line in seen[3:])


def test_the_uneven_elements_differ_in_length_and_are_ready_together():
    elements = ROOT / "examples/14-two-giants/elements"
    names = re.findall(r"^- (uneven-\d+)\.bst$", (elements / "uneven.bst").read_text(), re.M)
    units = []
    for name in names:
        text = (elements / f"{name}.bst").read_text()
        assert re.findall(r"^- filename: (\S+)$", text, re.M) == ["toolchain.bst"]
        units += re.findall(r"generate\.sh \w+ (\d+) 0 cxx$", text, re.M)
    assert units == ["256", "128", "64", "32"]


def test_a_host_without_time_is_told_so(tmp_path):
    """UX-2504: it built, failed every arm and said `no such file`."""
    script = tmp_path / ARMS.relative_to(ROOT)
    script.parent.mkdir(parents=True)
    script.write_text(ARMS.read_text().replace("/usr/bin/time", str(tmp_path / "no-time")))
    shutil.copy(ROOT / "examples/own_cache.sh", tmp_path / "examples")
    env = {**os.environ, "OUT": str(tmp_path / "out")}
    proc = subprocess.run(
        ["sh", str(script), "pairs"], env=env, cwd=tmp_path, capture_output=True, text=True, timeout=30
    )
    assert proc.returncode == 2 and "apt install time" in proc.stderr, (proc.returncode, proc.stderr)
    assert not (tmp_path / "out/builds.txt").exists() and "BGA-ARM-FAILED" not in proc.stdout


def test_the_owners_reading_runs_heavy():
    assert owner_reading.BY_NAME["heavy"].argv[-1] == "heavy"
    assert owner_reading.BY_NAME["heavy"].arms == ("off", "auto")


def test_the_owners_reading_runs_width():
    leg = owner_reading.BY_NAME["width"]
    assert leg.argv[-1] == "width" and leg.arms == ("quarter", "half", "most", "full", "plain")


def test_the_owners_reading_runs_uneven():
    leg = owner_reading.BY_NAME["uneven"]
    assert leg.argv[-1] == "uneven" and leg.arms == ("j-quarter", "j-half", "j-full", "auto", "pool-half")
