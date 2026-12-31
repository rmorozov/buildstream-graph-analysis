"""UX-3060: a composed `JOBS` that is a bare integer reaches the recipe; one that carries `-j` is emptied."""

import subprocess

import pytest

from tests import jobserver_peak
from tests.unit.test_bwrap_shim import _argv_with_jobs, _argv_without_jobs, _build_with_kind, _job_env_ops
from tools.jobserver import shim_policy

pytestmark = pytest.mark.usefixtures("pipes_let_go")

CLIENT = {"available": True, "jobserver_client": True}
HOLDER = {"available": True, "jobserver_client": False}
POLICIES = [("meson", CLIENT), ("meson", HOLDER), ("manual", CLIENT), ("manual", None), ("cmake", None)]
SEEN = [("4", "4"), ("4\n", "4\n"), (" 16 ", " 16 "), ("-j4", ""), ("-j 4", ""), ("--jobs=4", ""), ("", "")]


def _jobs(kind, probe, value):
    argv, _fd = _build_with_kind(kind, bst_args=_argv_with_jobs(value), ninja_probe=probe, wrapper_dir="/w")
    injected = _job_env_ops(argv)
    assert "MAKEFLAGS" in {op[1] for op in injected}, "no auth: nothing here is under test"
    composed = shim_policy._setenv_value(argv, "JOBS")
    return next((op[2] for op in injected if op[1] == "JOBS"), composed)  # bwrap's last --setenv wins


@pytest.mark.parametrize("kind,probe", POLICIES)
@pytest.mark.parametrize("composed,seen", SEEN)
def test_the_sandbox_sees(kind, probe, composed, seen):
    assert _jobs(kind, probe, composed) == seen


def test_an_absent_jobs_is_not_invented():
    argv, _fd = _build_with_kind("meson", bst_args=_argv_without_jobs(), ninja_probe=CLIENT, wrapper_dir="/w")
    assert [op[1] for op in _job_env_ops(argv)] == ["MAKEFLAGS"]


def test_a_recipes_own_flag_parses_and_ninja_holds_to_the_pool(tmp_path):
    """meson's `ninja -j ${JOBS}`, at a JOBS over the pool, through the shipped wrapper."""
    log = tmp_path / "log"
    jobserver_peak.ninja_jobs(tmp_path, log)
    ninja_dir = jobserver_peak.client("ninja").rpartition("/")[0]
    env = {**jobserver_peak.clean_env([jobserver_peak.WRAPPERS, ninja_dir]), "JOBS": "8"}
    top, _widths, left = jobserver_peak.under_make(tmp_path, "ninja -j $${JOBS} -C .", 2, env, log)
    assert (top, left) == (2, 0)
    dangling = subprocess.run([jobserver_peak.client("ninja"), "-j", "-C", "."], cwd=tmp_path, capture_output=True)
    assert dangling.returncode, "ninja takes a bare -j now: an emptied JOBS would need no repair"
