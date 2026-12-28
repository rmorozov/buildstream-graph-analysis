"""UX-3201: each step that ends differently under `--recc-metrics redirect` is one the guide names."""

import shutil
import subprocess

import pytest

from tests.jobserver_peak import REPO
from tools.native_trace import bwrap_shim

BASE = ["--ro-bind", "/", "/", "--tmpfs", "/tmp", "--dev", "/dev", "--proc", "/proc", "--dir", "/tmp/recc"]
FILE = "/tmp/recc/m"
#: a step on `$RECC_METRICS_FILE`: what the guide calls it.
STEPS = {
    'rm -rf "$(dirname "$RECC_METRICS_FILE")"': "removing or renaming its directory",
    'ln "$RECC_METRICS_FILE" /tmp/recc/keep': "hard-linking it out of there",
    'test ! -e "$RECC_METRICS_FILE"': "testing that it is not there yet",
}


def _entry():
    text = (REPO / "docs/guides/cli.md").read_text(encoding="utf-8")
    return next(line for line in text.splitlines() if "--recc-metrics off|redirect" in line)


@pytest.mark.parametrize("name", STEPS.values())
def test_the_guide_names_the_step(name):
    assert name in _entry()


def test_those_are_the_steps_that_differ(tmp_path):
    real = shutil.which("bwrap")
    if real is None or subprocess.run([real, *BASE, "true"], capture_output=True).returncode:
        pytest.skip("this host has no bwrap that runs")
    env = ["--setenv", "RECC_ENABLE_METRICS", "1", "--setenv", "RECC_METRICS_FILE", FILE]
    bind = tmp_path / "bind"
    bind.mkdir()
    ends = {}
    for pid, step in enumerate(STEPS):
        made = 'test -e "$RECC_METRICS_FILE" || : > "$RECC_METRICS_FILE"; ' if step.startswith("ln") else ""
        for redirect in (None, str(tmp_path)):
            plan = bwrap_shim.recc_metrics_plan(env, "/tmp/.t", pid, redirect)
            argv = bwrap_shim.build_shim_argv(
                real, [*BASE, *env, "sh", "-c", made + step], str(bind), "/tmp/.t", "", "/tmp/.t/l",
                recc_metrics_file=bwrap_shim._probe_redirect(plan)[0]["file"],
            )  # fmt: skip
            done = subprocess.run(argv, capture_output=True, text=True, timeout=60)
            ends.setdefault(step, []).append(done.returncode)
    assert ends == dict.fromkeys(STEPS, [0, 1])
