"""`UX-2182`: a workflow job that runs `make test` lets an unprivileged user namespace mount first, or the
minted-pool walk's no-/proc cells red on Ubuntu's AppArmor default (timing.yml did, 59e80833)."""

import pathlib
import re

import yaml

REPO = pathlib.Path(__file__).resolve().parents[2]
SUITE = re.compile(r"(^|[;&|\s])make test(-shard)?(\s|$)", re.M)
SYSCTL = "kernel.apparmor_restrict_unprivileged_userns=0"


def unprotected(workflow):
    """(job, step) pairs that run the suite before any step of their job sets the sysctl."""
    out = []
    for job, body in (workflow.get("jobs") or {}).items():
        allowed = False
        for step in body.get("steps") or []:
            run = step.get("run") or ""
            allowed = allowed or SYSCTL in run
            if SUITE.search(run) and not allowed:
                out.append((job, step.get("name", run[:40])))
    return out


def test_every_job_that_runs_the_suite_sets_the_sysctl_first():
    found = {
        path.name: unprotected(yaml.safe_load(path.read_text(encoding="utf-8")))
        for path in sorted((REPO / ".github/workflows").glob("*.yml"))
    }
    assert {name: rows for name, rows in found.items() if rows} == {}


def test_a_suite_step_before_the_sysctl_is_found():
    workflow = {"jobs": {"t": {"steps": [{"run": "make test"}, {"run": f"sudo sysctl -w {SYSCTL}"}]}}}
    assert unprotected(workflow) == [("t", "make test")]


def test_a_tier_is_not_the_suite():
    assert unprotected({"jobs": {"t": {"steps": [{"run": "PYTEST_XDIST= make test-small"}]}}}) == []


def unlimited(workflow):
    """`UX-2759`: the jobs that state no `timeout-minutes` within GitHub's own 360."""
    limits = {job: body.get("timeout-minutes") for job, body in (workflow.get("jobs") or {}).items()}
    return [job for job, limit in limits.items() if not isinstance(limit, int) or not 0 < limit <= 360]


def test_every_job_states_its_limit():
    found = {
        path.name: unlimited(yaml.safe_load(path.read_text(encoding="utf-8")))
        for path in sorted((REPO / ".github/workflows").glob("*.yml"))
    }
    assert len(found) >= 7
    assert {name: jobs for name, jobs in found.items() if jobs} == {}, "one stalled step may hold a runner for 6 hours"


def outside_a_cgroup(workflow):
    """`UX-4672`: (job, step) pairs that run the suite without the cgroup its lab cells need, which then skip."""
    return [
        (job, step.get("name", step["run"][:40]))
        for job, body in (workflow.get("jobs") or {}).items()
        for step in body.get("steps") or []
        if SUITE.search(step.get("run") or "")
        and "tools/ci_lab_cgroup.sh make test" not in " ".join(step["run"].split())
    ]


def test_every_job_that_runs_the_suite_gives_the_lab_a_cgroup():
    found = {
        path.name: outside_a_cgroup(yaml.safe_load(path.read_text(encoding="utf-8")))
        for path in sorted((REPO / ".github/workflows").glob("*.yml"))
    }
    assert {name: rows for name, rows in found.items() if rows} == {}


def test_a_suite_step_outside_the_cgroup_is_found():
    workflow = {"jobs": {"t": {"steps": [{"run": "make test"}, {"run": "tools/ci_lab_cgroup.sh make test"}]}}}
    assert outside_a_cgroup(workflow) == [("t", "make test")]
