"""UX-1456: the host's own GNU make, as the jobserver, with the token-holding
wrapper inside its recipes - the wrapper's threads plus every other job
never exceed `-jN` at any instant, and make finds every token home at
exit (it prints `INTERNAL: Exiting with N jobserver tokens` otherwise). Each fake
linker logs its start and end in nanoseconds with its width; the
reading is the peak of the summed widths over time, never a wall.
"""

import os
import pathlib
import shutil
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
WRAPPERS = REPO / "tools/native_trace/wrappers"
NO_MAKE = "GNU make is not installed on the host"

pytestmark = [pytest.mark.skipif(not shutil.which("make"), reason=NO_MAKE), pytest.mark.timeout(120)]


def _linker(bin_dir, log):
    tool = bin_dir / "ld.lld"
    tool.write_text(
        "#!/bin/sh\n"
        'case "$1" in --help) exit 0 ;; esac\n'
        'case "$1" in --threads=*) w=${1#--threads=} ;; *) w=1 ;; esac\n'
        f'echo "$(date +%s.%N) +$w" >> "{log}"\n'
        f'case "$MAKEFLAGS" in *jobserver-auth=fifo:*) echo fifo > "{log}.auth" ;; *jobserver-auth*) echo fds > "{log}.auth" ;; esac\n'
        "sleep 0.3\n"
        f'echo "$(date +%s.%N) -$w" >> "{log}"\n'
    )
    tool.chmod(0o755)


def _build(tmp_path, jobs, targets, plus):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "widths.log"
    _linker(bin_dir, log)
    names = " ".join(f"t{i}" for i in range(targets))
    prefix = "+" if plus else ""
    (tmp_path / "Makefile").write_text(f"all: {names}\n{names}:\n\t{prefix}ld.lld\n.PHONY: all {names}\n")
    env = {
        **os.environ,
        "PATH": f"{WRAPPERS}{os.pathsep}{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "BGA_WRAPPER_ACQUIRE_MS": "2000",
    }
    env.pop("MAKEFLAGS", None)
    env.pop("BST_TRACE_WRAPPER_CAP", None)
    proc = subprocess.run(
        ["make", f"-j{jobs}", "-C", str(tmp_path)], env=env, capture_output=True, text=True, timeout=110
    )
    assert proc.returncode == 0, proc.stderr
    assert "jobserver tokens" not in proc.stderr, "make counted its tokens home and found a gap"
    events = []
    for line in log.read_text().splitlines():
        stamp, delta = line.split()
        events.append((float(stamp), int(delta)))
    events.sort(key=lambda event: (event[0], event[1] < 0))  # a tie counts the start first: never reads low
    running, peak, widths = 0, 0, []
    for _, delta in events:
        running += delta
        peak = max(peak, running)
        if delta > 0:
            widths.append(delta)
    assert running == 0
    auth = tmp_path / "widths.log.auth"
    return peak, widths, proc.stderr, auth.read_text().strip() if auth.exists() else None


@pytest.mark.parametrize("jobs, targets", [(1, 4), (2, 6), (4, 12), (16, 3), (16, 40)])
def test_a_plus_recipe_never_passes_the_ceiling(tmp_path, jobs, targets):
    peak, widths, _, _ = _build(tmp_path, jobs, targets, plus=True)
    assert len(widths) == targets
    assert peak <= jobs, f"{peak} threads at once under -j{jobs}"


def test_a_spare_slot_is_taken_by_the_wrapper(tmp_path):
    """Three linkers under -j16: thirteen tokens sit idle unless a wrapper takes them."""
    peak, widths, _, _ = _build(tmp_path, 16, targets=3, plus=True)
    assert max(widths) > 1
    assert peak <= 16


def test_a_line_without_plus_runs_each_tool_on_its_implicit_token(tmp_path):
    """make 4.3 closes its fds for this line but keeps the auth (UX-1452): named, never read. make 4.4's
    `fifo:` stays reachable, so the wrapper may join; a make that drops the auth leaves nothing to name."""
    peak, widths, stderr, auth = _build(tmp_path, 4, targets=8, plus=False)
    assert peak <= 4
    if auth == "fds":
        assert widths == [1] * 8
        assert "jobserver unavailable" in stderr, "a kept auth with closed fds is named"
    else:
        assert "jobserver unavailable" not in stderr
