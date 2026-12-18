"""UX-1522: samurai 1.3 has no jobserver client (its binary names no `MAKEFLAGS`), so
`meson compile` (1.12.1) on a samu backend under make 4.4 -jN runs samu's own default
width, past the ceiling, on either auth style. Canary: it reds when a samurai pin joins
the pool, and the row to revisit is UX-1522. The control, `meson compile -j N`, holds
the ceiling on the same meter. Nothing is wrapped.
"""

import subprocess

import pytest

from tests import jobserver_peak

pytestmark = pytest.mark.timeout(180)
EDGES = 12
JOBS = 2
MESON = (
    "project('p', [])\nforeach i : range(12)\n"
    "  custom_target('o@0@'.format(i), output: 'o@0@'.format(i), command: ['fakecc', '@OUTPUT@'],\n"
    "    build_by_default: true)\nendforeach\n"
)


def _compile(tmp_path, style, extra=""):
    bin_dir, log, src = tmp_path / "bin", tmp_path / "widths.log", tmp_path / "src"
    jobserver_peak.fake_tool(bin_dir, "fakecc", log)
    src.mkdir()
    (src / "meson.build").write_text(MESON)
    meson = jobserver_peak.client("meson")
    env = {**jobserver_peak.clean_env([bin_dir]), "NINJA": jobserver_peak.client("samu")}
    done = subprocess.run([meson, "setup", str(tmp_path / "build"), str(src)], env=env, capture_output=True, text=True)
    assert done.returncode == 0 and "Found samurai" in done.stdout, done.stdout + done.stderr
    top, widths, running = jobserver_peak.under_make(
        tmp_path, f"{meson} compile -C build{extra}", JOBS, env, log, style
    )
    assert running == 0 and len(widths) == EDGES, f"{len(widths)} of {EDGES} commands ran, {running} unfinished"
    return top


@pytest.mark.parametrize("style", ["fifo", "pipe"])
def test_samurai_runs_its_own_width_past_the_ceiling(tmp_path, style):
    top = _compile(tmp_path, style)
    assert top > JOBS, f"{top} at once under -j{JOBS} ({style}): samurai joined the pool - revisit UX-1522"


def test_meson_compile_with_its_own_j_holds_the_ceiling(tmp_path):
    assert _compile(tmp_path, "fifo", extra=f" -j {JOBS}") <= JOBS
