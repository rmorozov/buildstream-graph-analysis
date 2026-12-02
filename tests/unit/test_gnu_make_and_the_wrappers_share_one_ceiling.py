"""UX-1456: the pinned GNU make 4.4 on each auth style, as the jobserver, with the token-holding
wrapper inside its recipes - the wrapper's threads plus every other job
never exceed `-jN` at any instant, and make finds every token home at
exit (it prints `INTERNAL: Exiting with N jobserver tokens` otherwise). Each fake
linker logs its start and end in nanoseconds with its width; the
reading is the peak of the summed widths over time, never a wall.
"""

import subprocess

import pytest

from tests import jobserver_peak

WRAPPERS = jobserver_peak.WRAPPERS
pytestmark = pytest.mark.timeout(120)


def _build(tmp_path, jobs, targets, plus, style="pipe"):
    bin_dir = tmp_path / "bin"
    log = tmp_path / "widths.log"
    jobserver_peak.fake_tool(bin_dir, "ld.lld", log, auth_log=f"{log}.auth")
    names = " ".join(f"t{i}" for i in range(targets))
    prefix = "+" if plus else ""
    (tmp_path / "Makefile").write_text(f"all: {names}\n{names}:\n\t{prefix}ld.lld\n.PHONY: all {names}\n")
    env = jobserver_peak.clean_env([WRAPPERS, bin_dir])
    proc = subprocess.run(
        [str(jobserver_peak.client("make")), f"-j{jobs}", f"--jobserver-style={style}", "-C", str(tmp_path)],
        env=env,
        capture_output=True,
        text=True,
        timeout=110,
    )
    assert proc.returncode == 0, proc.stderr
    assert "jobserver tokens" not in proc.stderr, "make counted its tokens home and found a gap"
    peak, widths, running = jobserver_peak.peak(log)
    assert running == 0
    auth = tmp_path / "widths.log.auth"
    return peak, widths, proc.stderr, auth.read_text().strip() if auth.exists() else None


STYLES = pytest.mark.parametrize("style", ["pipe", "fifo"])


@STYLES
@pytest.mark.parametrize("jobs, targets", [(1, 4), (2, 6), (4, 12), (16, 3), (16, 40)])
def test_a_plus_recipe_never_passes_the_ceiling(tmp_path, jobs, targets, style):
    peak, widths, _, _ = _build(tmp_path, jobs, targets, plus=True, style=style)
    assert len(widths) == targets
    assert peak <= jobs, f"{peak} threads at once under -j{jobs}"


@STYLES
def test_a_spare_slot_is_taken_by_the_wrapper(tmp_path, style):
    """Three linkers under -j16: thirteen tokens sit idle unless a wrapper takes them."""
    peak, widths, _, _ = _build(tmp_path, 16, targets=3, plus=True, style=style)
    assert max(widths) > 1
    assert peak <= 16


@STYLES
def test_a_line_without_plus_runs_each_tool_on_its_implicit_token(tmp_path, style):
    """make 4.3 closes its fds for this line but keeps the auth (UX-1452): named, never read. make 4.4's
    `fifo:` stays reachable, so the wrapper may join; a make that drops the auth leaves nothing to name."""
    peak, widths, stderr, auth = _build(tmp_path, 4, targets=8, plus=False, style=style)
    assert peak <= 4
    assert auth == ("fds" if style == "pipe" else "fifo"), "the style asked for is the style make spoke"
    if auth == "fds":
        assert widths == [1] * 8
        assert "jobserver unavailable" in stderr, "a kept auth with closed fds is named"
    else:
        assert "jobserver unavailable" not in stderr
