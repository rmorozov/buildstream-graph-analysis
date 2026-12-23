"""UX-2759: every CI job states a time limit, and a stalled mirror costs one try of the package install.

One `apt-get` held a runner for two hours: no job stated
`timeout-minutes`, so GitHub's 360 minutes applied.
"""

import os
import pathlib
import re
import subprocess
import sys
import time

import pytest
import yaml

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tests"))

import tiers

WORKFLOWS = sorted((REPO / ".github/workflows").glob("*.y*ml"))
#: The two that run for every merge or every day; a third already bounds its own steps.
BOUNDED_INSTALLS = ("ci.yml", "timing.yml")
INSTALL = REPO / "tools/ci_apt.sh"
GITHUB_DEFAULT_MIN = 360


def _jobs(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"]


ALL_JOBS = [(path.name, name, job) for path in WORKFLOWS for name, job in _jobs(path).items()]


def _installs():
    return [
        (name, job, step)
        for workflow, name, job in ALL_JOBS
        if workflow in BOUNDED_INSTALLS
        for step in job["steps"]
        if "ci_apt.sh" in str(step.get("run", ""))
    ]


@pytest.mark.parametrize("workflow,name,job", ALL_JOBS, ids=[f"{w}:{n}" for w, n, _ in ALL_JOBS])
def test_every_job_states_its_limit(workflow, name, job):
    limit = job.get("timeout-minutes")
    assert isinstance(limit, int), f"{workflow}: {name} states no timeout-minutes, so it may hold a runner for 6 hours"
    assert 0 < limit <= GITHUB_DEFAULT_MIN, f"{workflow}: {name} may run {limit} minutes"


def test_a_package_install_goes_through_the_bounded_one():
    raw = [
        f"{workflow}: {name}"
        for workflow, name, job in ALL_JOBS
        if workflow in BOUNDED_INSTALLS
        for step in job["steps"]
        if re.search(r"\bapt(-get)?\s", str(step.get("run", "")))
    ]
    assert raw == [], f"{raw} call apt-get with no bound of their own; use tools/ci_apt.sh"


def test_an_install_step_outlasts_its_tries_and_not_its_job():
    source = INSTALL.read_text(encoding="utf-8")
    tries = len(re.search(r"for try in ([\d ]+);", source).group(1).split())
    limit = int(re.search(r"CI_APT_TRY_S:-(\d+)", source).group(1))
    grace = int(re.search(r"timeout -k (\d+)", source).group(1))
    found = _installs()
    assert len(found) >= 7, [name for name, _, _ in found]
    for name, job, step in found:
        minutes = step.get("timeout-minutes")
        assert isinstance(minutes, int), f"{name}: the install step states no limit"
        assert tries * (limit + grace) < minutes * 60, f"{name}: the step ends before the last try does"
        assert minutes < job["timeout-minutes"], f"{name}: the job ends before its install step does"


def test_the_daily_small_tier_reaches_its_own_bound_before_the_jobs():
    job = _jobs(REPO / ".github/workflows/timing.yml")["single-process"]
    steps = sum(step.get("timeout-minutes", 0) for step in job["steps"])
    assert job["timeout-minutes"] * 60 >= tiers.SMALL_TIER_BACKSTOP_1P_S + steps * 60


def _program(directory, name, body):
    path = directory / name
    path.write_text(f"#!/bin/sh\n{body}\n")
    path.chmod(0o755)


@pytest.fixture
def mirror(tmp_path):
    """A PATH whose `apt-get update` stalls while a `stalls` file has lines, and logs each call."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _program(bin_dir, "sudo", 'exec "$@"')
    _program(bin_dir, "dpkg", f'echo "dpkg $*" >> {tmp_path}/calls')
    _program(
        bin_dir,
        "apt-get",
        f"""echo "apt-get $*" >> {tmp_path}/calls
if [ "$1" = update ] && [ -s {tmp_path}/stalls ]; then
    sed -i 1d {tmp_path}/stalls
    sleep 600 & echo $! >> {tmp_path}/stalled
    wait
fi""",
    )

    def run(stalls):
        (tmp_path / "stalls").write_text("x\n" * stalls)
        env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "CI_APT_TRY_S": "1"}
        started = time.monotonic()
        done = subprocess.run([INSTALL, "strace", "time"], env=env, capture_output=True, text=True, timeout=60)
        calls = (tmp_path / "calls").read_text().splitlines()
        stalled = tmp_path / "stalled"
        return done, calls, stalled.read_text().split() if stalled.exists() else [], time.monotonic() - started

    return run


def test_a_stalled_mirror_costs_one_try(mirror):
    done, calls, stalled, wall = mirror(stalls=1)
    assert done.returncode == 0, done.stdout + done.stderr
    assert len(stalled) == 1 and wall < 30
    assert calls[-3:] == ["dpkg --configure -a", "apt-get update", "apt-get install -y strace time"]
    assert calls.count("apt-get update") == 2
    left = [pid for pid in stalled if pathlib.Path(f"/proc/{pid}/cmdline").exists() and _runs(pid)]
    assert left == [], f"the stalled try left {left} running"


def _runs(pid):
    try:
        return pathlib.Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[0] not in "ZX"
    except OSError:
        return False


def test_a_mirror_that_never_answers_reds_the_step(mirror):
    done, calls, _stalled, _wall = mirror(stalls=9)
    assert done.returncode == 1
    assert calls.count("apt-get update") == 3 and "strace time" in done.stderr
