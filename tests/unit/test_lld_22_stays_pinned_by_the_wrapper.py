"""UX-1483: lld 22 has no jobserver client (`--thinlto-jobs=jobserver` is refused,
`--help` never says "jobserver"), so the wrapper keeps pinning it with
`--threads=<held tokens + 1>`. The canary reds when a pin gains the flag; the
row to revisit is UX-1483. The link tests run real ThinLTO objects through real
lld 22 inside make 4.4 beside other jobs; a shim between wrapper and lld logs
the width the wrapper passed, and the peak of summed widths stays <= -jN.
"""

import shutil
import subprocess

import pytest

from tests import jobserver_peak

WRAPPERS = jobserver_peak.WRAPPERS
pytestmark = [
    pytest.mark.skipif(not shutil.which("clang"), reason="clang is not installed on the host"),
    pytest.mark.timeout(240),
]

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


def _link(tmp_path, jobs):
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
    proc = _run([str(jobserver_peak.client("make")), f"-j{jobs}", "-C", str(tmp_path)], env=env)
    assert proc.returncode == 0, proc.stderr + proc.stdout
    assert "jobserver tokens" not in proc.stderr
    return jobserver_peak.peak(log), flags.read_text().split()


@pytest.mark.parametrize("jobs", [4, 2])
def test_a_thinlto_link_stays_inside_the_ceiling(tmp_path, jobs):
    (peak, widths, running), _ = _link(tmp_path, jobs)
    assert running == 0
    assert peak <= jobs, f"{peak} threads at once under -j{jobs}: {widths}"
    assert subprocess.run([str(tmp_path / "out")]).returncode == 7


def test_make_j1_hands_the_wrapper_no_jobserver_so_nothing_is_pinned(tmp_path):
    """Finding (UX-1483): -j1 has no jobserver auth, the wrapper execs lld unpinned (the shim reads that as nproc threads, what lld does)."""
    _, seen = _link(tmp_path, 1)
    assert seen == ["none"]
