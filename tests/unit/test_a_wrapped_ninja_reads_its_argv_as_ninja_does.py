"""UX-1487 (PR #361, fourth review): the ninja wrapper reads argv with ninja's own
getopt, one scan for the probe and the width - an option's value is not an option
(`-C -j8` names a directory), and `--` ends the options (`-- -t` is a target). Real
ninja 1.11 (host) and 1.13 (pinned) under make -j1, bare and wrapped, build the
same four independent jobs; wrapped, their peak is 1.
"""

import shutil
import subprocess

import pytest

from tests import jobserver_peak

WRAPPERS = jobserver_peak.WRAPPERS
pytestmark = pytest.mark.timeout(240)

BUILD = """rule run
  command = job && touch $out
build p1: run
build p2: run
build p3: run
build p4: run
build all: phony p1 p2 p3 p4
build normal: phony p1 p2 p3 p4
build -t: phony p1 p2 p3 p4
"""
# (the recipe's argv, the directory holding build.ninja)
CASES = [
    ("-C -j8 all", "-j8"),
    ("-C -t all", "-t"),
    ("-vC -j8 all", "-j8"),
    ("-vj8 all", "."),
    ("-- normal", "."),
    ("-- -t", "."),
]


def _ninja(version, bin_dir):
    if version == "1.13":
        (bin_dir / "ninja").symlink_to(jobserver_peak.client("ninja"))
    elif not shutil.which("ninja"):
        pytest.skip("no ninja on the host PATH")


def _build(root, argv, build_dir, version, wrapped):
    """make -j1 runs `ninja argv` once; returns (make's result, the peak of the jobs, the outputs built)."""
    root.mkdir()
    bin_dir = root / "bin"
    log = root / "jobs.log"
    jobserver_peak.fake_tool(bin_dir, "job", log, sleep=0.2)
    _ninja(version, bin_dir)
    work = root / "w"
    (work / build_dir).mkdir(parents=True)
    (work / build_dir / "build.ninja").write_text(BUILD)
    (work / "Makefile").write_text(f"all:\n\tninja {argv}\n")
    env = jobserver_peak.clean_env([*([WRAPPERS] if wrapped else []), bin_dir])
    done = subprocess.run(
        [shutil.which("make"), "-j1", "-C", str(work)], capture_output=True, text=True, timeout=200, env=env
    )
    built = sorted(p.name for p in (work / build_dir).iterdir() if p.name.startswith("p"))
    top = jobserver_peak.peak(log)[0] if log.exists() else 0
    return done, top, built


@pytest.mark.parametrize("version", ["1.11-host", "1.13"])
@pytest.mark.parametrize("argv,build_dir", CASES)
def test_wrapped_ninja_builds_what_bare_ninja_builds_one_job_at_a_time(tmp_path, argv, build_dir, version):
    bare, bare_peak, bare_built = _build(tmp_path / "bare", argv, build_dir, version, wrapped=False)
    assert bare.returncode == 0, bare.stderr
    assert bare_built == ["p1", "p2", "p3", "p4"]
    assert bare_peak > 1, "bare ninja ran its four jobs one at a time: the case cannot show a missing pin"
    wrapped, wrapped_peak, wrapped_built = _build(tmp_path / "wrapped", argv, build_dir, version, wrapped=True)
    assert wrapped.returncode == 0, wrapped.stderr
    assert wrapped_built == bare_built
    assert wrapped_peak == 1, f"`ninja {argv}` under make -j1 ran {wrapped_peak} jobs at once"
