"""UX-1483: lld 22 has no jobserver client (`--thinlto-jobs=jobserver` is refused,
`--help` never says "jobserver"), so the wrapper keeps pinning it with
`--threads=<held tokens + 1>`. The canary reds when a pin gains the flag; the
row to revisit is UX-1483. The link tests run real ThinLTO objects through real
lld 22 inside make 4.4 beside other jobs; a shim between wrapper and lld logs
the width the wrapper passed, and the peak of summed widths stays <= -jN.
"""

import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from tests import jobserver_peak

WRAPPERS = jobserver_peak.WRAPPERS
pytestmark = pytest.mark.timeout(240)
# Only the links compile ThinLTO objects; the argv cases and the canary need no compiler (PR #361 review 2).
needs_clang = pytest.mark.skipif(not shutil.which("clang"), reason="no clang on PATH")

START = "void _start(void){ asm volatile(\"mov $60,%eax\\n mov $7,%edi\\n syscall\"); }\n"


def _run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=200, **kw)


def test_lld_22_has_no_jobserver_flag():
    """Canary (UX-1483): a pin that gains the flag makes the wrapper pass it through untouched."""
    lld = str(jobserver_peak.client("ld.lld"))
    helped = _run([lld, "--help"])
    assert "jobserver" not in (helped.stdout + helped.stderr).lower()
    refused = _run([lld, "--thinlto-jobs=jobserver"])
    assert refused.returncode != 0
    assert "invalid job count: jobserver" in refused.stderr


def _link(tmp_path, jobs, make=None):
    """make 4.4 -jN: two fake jobs and a real ThinLTO link through the wrapper."""
    log = tmp_path / "widths.log"
    flags = tmp_path / "flags.log"
    bin_dir = tmp_path / "bin"
    jobserver_peak.fake_tool(bin_dir, "other", log, sleep=1)
    shim = bin_dir / "ld.lld"
    shim.write_text(
        "#!/bin/sh\n"
        'case "$1" in --help) exec "$REAL_LLD" --help ;; esac\n'
        "w=$(nproc); seen=none\n"
        'for a in "$@"; do case "$a" in --threads=*) w=${a#--threads=}; seen=$a ;; esac; done\n'
        f'echo "$seen" >> "{flags}"\n'
        f'echo "$(date +%s.%N) +$w" >> "{log}"\n'
        '"$REAL_LLD" "$@"; rc=$?\n'
        f'echo "$(date +%s.%N) -$w" >> "{log}"\n'
        "exit $rc\n"
    )
    shim.chmod(0o755)
    objs = []
    for i in range(6):
        src = tmp_path / f"f{i}.c"
        src.write_text(f"int f{i}(int x){{ return x * {i + 1}; }}\n" + (START if i == 0 else ""))
        obj = tmp_path / f"f{i}.o"
        done = _run(["clang", "-O1", "-ffreestanding", "-flto=thin", "-c", str(src), "-o", str(obj)])
        assert done.returncode == 0, done.stderr
        objs.append(obj.name)
    recipe = "+ld.lld -o out -e _start " + " ".join(objs)
    (tmp_path / "Makefile").write_text(f"all: a b link\na b:\n\t+other\nlink:\n\t{recipe}\n.PHONY: all a b link\n")
    env = jobserver_peak.clean_env([WRAPPERS, bin_dir])
    env["REAL_LLD"] = str(jobserver_peak.client("ld.lld"))
    proc = _run([str(make or jobserver_peak.client("make")), f"-j{jobs}", "-C", str(tmp_path)], env=env)
    assert proc.returncode == 0, proc.stderr + proc.stdout
    assert "jobserver tokens" not in proc.stderr
    return jobserver_peak.peak(log), flags.read_text().split()


@needs_clang
@pytest.mark.parametrize("jobs", [4, 2])
def test_a_thinlto_link_stays_inside_the_ceiling(tmp_path, jobs):
    (peak, widths, running), _ = _link(tmp_path, jobs)
    assert running == 0
    assert peak <= jobs, f"{peak} threads at once under -j{jobs}: {widths}"
    assert subprocess.run([str(tmp_path / "out")]).returncode == 7


@needs_clang
def test_make_j1_hands_the_wrapper_no_jobserver_and_it_pins_threads_1(tmp_path):
    """UX-1487: -j1 has no jobserver auth; the wrapper still pins lld to `--threads=1`, not every core."""
    _, seen = _link(tmp_path, 1)
    assert seen == ["--threads=1"]


@needs_clang
def test_make_j1_on_the_host_make_pins_threads_1_too(tmp_path):
    """make 4.3 sends `w -j1` and no auth: the same pin."""
    _, seen = _link(tmp_path, 1, make=shutil.which("make"))
    assert seen == ["--threads=1"]


def _argv_tool(tmp_path, name):
    """A shim `name` that records its argv; `--help` exits clean."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    out = tmp_path / "argv.log"
    shim = bin_dir / name
    shim.write_text(f'#!/bin/sh\ncase "$1" in --help|--version) exit 0 ;; esac\necho "$*" >> "{out}"\n')
    shim.chmod(0o755)
    return bin_dir, out


@pytest.mark.parametrize(
    "tool,recipe,want",
    [("ninja", "+ninja -j8 all", "-j 1 all"), ("ld.lld", "+ld.lld a", "a --threads=1 --thinlto-jobs=1")],
)
def test_each_wrapper_style_pins_its_own_flag_under_make_j1(tmp_path, tool, recipe, want):
    bin_dir, out = _argv_tool(tmp_path, tool)
    (tmp_path / "Makefile").write_text(f"all:\n\t{recipe}\n")
    env = jobserver_peak.clean_env([WRAPPERS, bin_dir])
    done = _run([shutil.which("make"), "-j1", "-C", str(tmp_path)], env=env)
    assert done.returncode == 0, done.stderr
    assert out.read_text().split("\n")[:-1] == [want]


@pytest.mark.parametrize("tool,argv", [("ninja", "-j8 all"), ("ld.lld", "a")])
def test_outside_make_nothing_is_added(tmp_path, tool, argv):
    bin_dir, out = _argv_tool(tmp_path, tool)
    env = jobserver_peak.clean_env([WRAPPERS, bin_dir])
    for name in ("MAKEFLAGS", "MAKELEVEL", "MFLAGS"):
        env.pop(name, None)
    done = _run([tool, *argv.split()], env=env)
    assert done.returncode == 0, done.stderr
    assert out.read_text().split("\n")[:-1] == [argv]


@pytest.mark.parametrize("tool,argv", [("ninja", "-j8 all"), ("ld.lld", "a")])
def test_a_wide_make_with_no_auth_is_left_alone(tmp_path, tool, argv):
    """`-j2` or wider with no auth is not serial: the pin stays off (UX-1487's Out of Scope)."""
    bin_dir, out = _argv_tool(tmp_path, tool)
    env = {**jobserver_peak.clean_env([WRAPPERS, bin_dir]), "MAKELEVEL": "1", "MAKEFLAGS": " -j4"}
    done = _run([tool, *argv.split()], env=env)
    assert done.returncode == 0, done.stderr
    assert out.read_text().split("\n")[:-1] == [argv]


def test_lld_dash_t_is_a_trace_link_not_a_probe(tmp_path):
    """`ld.lld -t` is --trace, a real link: it takes the serial pin and keeps its `-t` (ninja's `-t` is a tool mode)."""
    bin_dir, out = _argv_tool(tmp_path, "ld.lld")
    env = {**jobserver_peak.clean_env([WRAPPERS, bin_dir]), "MAKELEVEL": "1", "MAKEFLAGS": ""}
    done = _run(["ld.lld", "-t", "a.o"], env=env)
    assert done.returncode == 0, done.stderr
    assert out.read_text().split("\n")[:-1] == ["-t a.o --threads=1 --thinlto-jobs=1"]


@pytest.mark.parametrize("given", ["--threads=8", "--threads 8", "-threads=8"])
def test_a_recipes_own_width_does_not_beat_the_serial_pin(tmp_path, given):
    """lld takes the last `--threads`: the recipe's stays (codex on PR #361) and the wrapper's goes last."""
    bin_dir, out = _argv_tool(tmp_path, "ld.lld")
    env = {**jobserver_peak.clean_env([WRAPPERS, bin_dir]), "MAKELEVEL": "1", "MAKEFLAGS": ""}
    done = _run(["ld.lld", "-o", "x", *given.split(), "a.o"], env=env)
    assert done.returncode == 0, done.stderr
    assert out.read_text().split("\n")[:-1] == [f"-o x {given} a.o --threads=1 --thinlto-jobs=1"]


@pytest.mark.parametrize("given", ["--threads=64", "--threads 64"])
def test_a_recipes_own_width_does_not_beat_the_pooled_width(tmp_path, given):
    """Pooled under make 4.4 -j3: the last `--threads=W` is the wrapper's (1..3), never the recipe's 64."""
    bin_dir, out = _argv_tool(tmp_path, "ld.lld")
    (tmp_path / "Makefile").write_text(f"all:\n\t+ld.lld {given} -o x a.o\n")
    env = jobserver_peak.clean_env([WRAPPERS, bin_dir])
    make = str(jobserver_peak.client("make"))
    done = _run([make, "-j3", "--jobserver-style=pipe", "-C", str(tmp_path)], env=env)
    assert done.returncode == 0, done.stderr
    (line,) = out.read_text().split("\n")[:-1]
    assert line in {f"{given} -o x a.o --threads={w} --thinlto-jobs={w}" for w in (1, 2, 3)}, line


@pytest.mark.parametrize("tool,argv", [("ninja", "--version"), ("ninja", "-t targets"), ("ld.lld", "--help")])
def test_a_probe_under_serial_make_is_left_alone(tmp_path, tool, argv):
    """A probe runs no jobs; pinning it fed `-j 1` to a nested configure's `ninja --version` (UX-1487)."""
    bin_dir, out = _argv_tool(tmp_path, tool)
    env = {**jobserver_peak.clean_env([WRAPPERS, bin_dir]), "MAKELEVEL": "1", "MAKEFLAGS": ""}
    done = _run([tool, *argv.split()], env=env)
    assert done.returncode == 0, done.stderr
    seen = out.read_text().split("\n")[:-1] if out.exists() else []
    assert seen in ([], [argv]), f"the probe reached the tool as {seen}"  # the shim logs no --help/--version


CLANG_LINKS = 4  # the two ThinLTO ceiling links and the two make -j1 links


def _path_without_clang(farm, path=None):
    """A PATH with every command the host has but clang: one directory of symlinks, first on PATH wins."""
    farm.mkdir()
    seen = set()  # by name: `exists()` follows a link, so a dangling first one read as absent (merged-usr CI)
    for directory in (os.environ["PATH"] if path is None else path).split(os.pathsep):
        if not os.path.isdir(directory):
            continue
        for name in os.listdir(directory):
            if not name.startswith("clang") and name not in seen:
                seen.add(name)
                (farm / name).symlink_to(os.path.join(directory, name))
    return str(farm)


def test_the_farm_keeps_the_first_of_a_name_on_path(tmp_path):
    """UX-1483: `/bin` and `/usr/bin` both on PATH name each command twice; a dangling first one is still first."""
    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir()
    second.mkdir()
    (first / "tool").symlink_to(tmp_path / "gone")
    (second / "tool").write_text("#!/bin/sh\n")
    farm = Path(_path_without_clang(tmp_path / "farm", f"{first}{os.pathsep}{second}{os.pathsep}{first}"))
    assert os.readlink(farm / "tool") == str(first / "tool")


def test_a_host_without_clang_still_runs_the_argv_cases_and_the_canary(tmp_path):
    """PR #361 review 2: only the links that compile ThinLTO objects skip without clang; nothing else does."""
    me, report = Path(__file__), tmp_path / "junit.xml"
    env = {**os.environ, "PATH": _path_without_clang(tmp_path / "farm")}
    inner = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "no:xdist", str(me)]
    inner += [
        "-k",
        f"not {test_a_host_without_clang_still_runs_the_argv_cases_and_the_canary.__name__}",
    ]  # no recursion
    done = _run([*inner, f"--junitxml={report}"], env=env, cwd=me.parents[2])
    outcome = {case.get("name"): [c.tag for c in case] for case in ET.parse(report).getroot().iter("testcase")}
    skipped = sorted(name for name, tags in outcome.items() if "skipped" in tags)
    assert done.returncode == 0, done.stdout[-2000:]
    assert len(skipped) == CLANG_LINKS, f"skipped without clang: {skipped}"
    assert "test_lld_22_has_no_jobserver_flag" in outcome and len(outcome) - len(skipped) >= 13, sorted(outcome)
