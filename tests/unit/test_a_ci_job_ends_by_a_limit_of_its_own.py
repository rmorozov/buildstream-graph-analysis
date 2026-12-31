"""UX-2759: a stalled mirror costs one try of the package install, inside its step's limit and its job's.

One `apt-get` held a runner for two hours: no job stated
`timeout-minutes`, so GitHub's 360 minutes applied. That every job now
states one is `test_a_job_that_runs_the_suite_lets_it_unshare.py`'s,
which reads every workflow already.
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

#: The two that run for every merge or every day; a third already bounds its own steps.
BOUNDED_INSTALLS = ("ci.yml", "timing.yml")
INSTALL = REPO / "tools/ci_apt.sh"


def _jobs(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"]


ALL_JOBS = [
    (file, name, job) for file in BOUNDED_INSTALLS for name, job in _jobs(REPO / ".github/workflows" / file).items()
]


def _installs():
    return [
        (name, job, step)
        for _workflow, name, job in ALL_JOBS
        for step in job["steps"]
        if "ci_apt.sh" in str(step.get("run", ""))
    ]


def test_a_package_install_goes_through_the_bounded_one():
    raw = [
        f"{workflow}: {name}"
        for workflow, name, job in ALL_JOBS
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
    assert calls[-3:] == [
        "dpkg --configure -a",
        "apt-get update",
        "apt-get -o DPkg::Lock::Timeout=-1 install -y strace time",
    ]
    assert calls.count("apt-get update") == 2
    left = [pid for pid in stalled if pathlib.Path(f"/proc/{pid}/cmdline").exists() and _runs(pid)]
    assert left == [], f"the stalled try left {left} running"


LOCKED = "dpkg: error: dpkg database lock was locked by /usr/bin/dpkg process with pid 2664"


def test_a_cut_try_waits_for_the_dpkg_it_left(tmp_path):
    """UX-4603: the first install is cut while its dpkg unpacks, and that dpkg lives 2 s longer."""
    bin_dir, calls = tmp_path / "bin", tmp_path / "calls"
    bin_dir.mkdir()
    _program(bin_dir, "sudo", 'exec "$@"')
    # The holder drops its own lock: a pid nobody reaps still answers `kill -0`.
    _program(
        bin_dir, "dpkg", f'if [ -e {tmp_path}/lock ]; then echo "{LOCKED}" >&2; exit 2; fi\necho configured >> {calls}'
    )
    _program(
        bin_dir,
        "apt-get",
        f"""case "$*" in *install*) ;; *) exit 0 ;; esac
[ -e {tmp_path}/cut ] && echo installed >> {calls} && exit 0
touch {tmp_path}/cut {tmp_path}/lock
setsid sh -c 'sleep 6; rm {tmp_path}/lock' >/dev/null 2>&1 &
sleep 600""",
    )
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "CI_APT_TRY_S": "4"}
    done = subprocess.run([INSTALL, "strace"], env=env, capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stdout + done.stderr
    assert calls.read_text().split() == ["configured", "configured", "installed"]


def test_a_dpkg_that_fails_is_not_waited_for(mirror, tmp_path):
    _program(tmp_path / "bin", "dpkg", f'echo "dpkg $*" >> {tmp_path}/calls; echo "broken database" >&2; exit 2')
    done, calls, _stalled, _wall = mirror(stalls=0)
    assert done.returncode == 1 and done.stderr.count("broken database") == 3, done.stderr
    assert calls == ["dpkg --configure -a"] * 3


def _runs(pid):
    try:
        return pathlib.Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[0] not in "ZX"
    except OSError:
        return False


def test_a_mirror_that_never_answers_reds_the_step(mirror):
    done, calls, _stalled, _wall = mirror(stalls=9)
    assert done.returncode == 1
    assert calls.count("apt-get update") == 3 and "strace time" in done.stderr
