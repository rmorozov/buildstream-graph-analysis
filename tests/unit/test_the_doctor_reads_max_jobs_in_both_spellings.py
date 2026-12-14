"""UX-1944: the doctor reads `--max-jobs=64` as it reads `--max-jobs 64`."""

import pytest

from tools import jobserver_preflight as preflight

HOST = {
    "cpus": 4,
    "host_cpus": 4,
    "nofile_soft": 1 << 20,
    "fit_sets": 0,
    "nofile_hard": 1 << 20,
    "memory": 64 << 30,
    "bound_by": "meminfo",
}


@pytest.mark.parametrize("given", [["--max-jobs=64"], ["--max-jobs", "64"], ["--max-jobs=2", "--max-jobs=64"]])
def test_the_capture_s_max_jobs_is_read_and_warned_against_the_cpus(tmp_path, given):
    checks = preflight.preflight(
        str(tmp_path), ["bst", *given, "build", "a.bst"], show=lambda *_: ([], None), host=lambda: HOST
    )
    assert "at max-jobs 64 (the capture's)" in checks[-1]["summary"]
    assert [c["status"] for c in checks if c["id"] == "jobserver-cpus"] == ["warn"]
