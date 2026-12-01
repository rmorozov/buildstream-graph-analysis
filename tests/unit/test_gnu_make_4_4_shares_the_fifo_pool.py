"""UX-1480: GNU make 4.4.1, whose default auth is `--jobserver-auth=fifo:PATH`,
as the jobserver under the token-holding wrappers: the peak of the summed
`--threads` widths stays at or under `-jN`, every token is home at exit (make
prints `jobserver tokens` otherwise), flat and recursive, `+` and not. Under
fifo a line without `+` keeps a path to the pool, so the wrapper still joins.
"""

import subprocess

import pytest

from tests import jobserver_peak

WRAPPERS = jobserver_peak.WRAPPERS
pytestmark = pytest.mark.timeout(120)


def _run(tmp_path, makefile, jobs, extra=("--jobserver-style=fifo",), subs=()):
    bin_dir = tmp_path / "bin"
    log = tmp_path / "widths.log"
    jobserver_peak.fake_tool(bin_dir, "ld.lld", log)
    (tmp_path / "Makefile").write_text(makefile)
    for name, text in subs:
        (tmp_path / name).mkdir()
        (tmp_path / name / "Makefile").write_text(text)
    make = jobserver_peak.client("make")
    env = jobserver_peak.clean_env([WRAPPERS, bin_dir])
    proc = subprocess.run(
        [str(make), f"-j{jobs}", *extra, "-C", str(tmp_path)], env=env, capture_output=True, text=True, timeout=110
    )
    assert proc.returncode == 0, proc.stderr
    assert "jobserver tokens" not in proc.stderr, "make counted its tokens home and found a gap"
    top, widths, running = jobserver_peak.peak(log)
    assert running == 0
    assert top <= jobs, f"{top} threads at once under -j{jobs}"
    return top, widths, proc.stderr


def _flat(targets, plus):
    names = " ".join(f"t{i}" for i in range(targets))
    return f"all: {names}\n{names}:\n\t{'+' if plus else ''}ld.lld\n.PHONY: all {names}\n"


def test_the_client_is_make_4_4():
    out = subprocess.run([str(jobserver_peak.client("make")), "--version"], capture_output=True, text=True).stdout
    assert out.startswith("GNU Make 4.4"), out


@pytest.mark.parametrize("jobs, targets", [(1, 4), (2, 6), (4, 12), (16, 3), (16, 40)])
def test_a_plus_recipe_holds_the_ceiling(tmp_path, jobs, targets):
    _, widths, _ = _run(tmp_path, _flat(targets, plus=True), jobs)
    assert len(widths) == targets


@pytest.mark.parametrize("jobs, targets", [(2, 6), (4, 12), (16, 3)])
def test_a_line_without_plus_still_joins_the_fifo_pool(tmp_path, jobs, targets):
    """make 4.4 keeps the fifo path in MAKEFLAGS on a plain line: no warning, and a spare slot widens."""
    _, widths, stderr = _run(tmp_path, _flat(targets, plus=False), jobs)
    assert len(widths) == targets
    assert "jobserver unavailable" not in stderr
    if targets < jobs:
        assert max(widths) > 1


@pytest.mark.parametrize("plus", [True, False])
def test_recursive_make_holds_the_ceiling(tmp_path, plus):
    sub = _flat(3, plus=plus)
    top = "all: a b\na b:\n\t+$(MAKE) -C sub$@\n.PHONY: all a b\n"
    _run(tmp_path, top, 6, subs=[("suba", sub), ("subb", sub)])


def test_a_recursive_sub_make_that_is_not_plus_still_holds(tmp_path):
    """A top line without `+` runs the sub-make off the implicit token with auth kept."""
    sub = _flat(3, plus=True)
    top = "all: a b\na b:\n\t$(MAKE) -C sub$@\n.PHONY: all a b\n"
    _run(tmp_path, top, 6, subs=[("suba", sub), ("subb", sub)])


@pytest.mark.parametrize("jobs, targets", [(4, 12), (16, 40)])
def test_the_pipe_style_holds_the_same_peak(tmp_path, jobs, targets):
    _run(tmp_path, _flat(targets, plus=True), jobs, extra=("--jobserver-style=pipe",))


def test_a_spare_slot_is_taken_by_the_wrapper(tmp_path):
    """Three linkers under -j16: thirteen tokens sit idle unless a wrapper takes them."""
    _, widths, _ = _run(tmp_path, _flat(3, plus=True), 16)
    assert max(widths) > 1
