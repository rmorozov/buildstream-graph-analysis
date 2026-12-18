"""UX-2014: a `project.conf` that is not a mapping, or whose `variables` is not one, declares nothing and the doctor says so."""

import pytest

from tools import jobserver_preflight as preflight
from tools.bst_extract_run import _read_bga_jobserver_env
from tools.bst_native_build_tracer import _declared_jobserver_env

HOST = {
    "cpus": 8,
    "host_cpus": 8,
    "nofile_soft": 1 << 20,
    "fit_sets": 0,
    "nofile_hard": 1 << 20,
    "memory": 64 << 30,
    "bound_by": "meminfo",
}
CASES = {
    "list": b"- a\n- b\n",
    "scalar": b"hello\n",
    "varscalar": b"variables: 3\n",
    "varlist": b"variables: [a]\n",
    "emptylist": b"[]\n",
    "varempty": b"variables: []\n",
    "varnull": b"variables:\n",
    "nonutf8": b"name: \xff\n",
    "dir": None,
}


def _project(tmp_path, body):
    conf = tmp_path / "project.conf"
    conf.mkdir() if body is None else conf.write_bytes(body)
    return str(tmp_path)


@pytest.mark.parametrize("case", CASES)
def test_both_readers_return_no_declaration(tmp_path, case):
    project = _project(tmp_path, CASES[case])
    assert (_declared_jobserver_env(project), _read_bga_jobserver_env(project)) == (None, [])


@pytest.mark.parametrize("case", CASES)
def test_the_doctor_names_the_file_it_could_not_read(tmp_path, case):
    project = _project(tmp_path, CASES[case])
    checks = preflight.preflight(project, ["bst", "build", "a.bst"], show=lambda *_: ([], None), host=lambda: HOST)
    said = [c["summary"] for c in checks if c["id"] == "jobserver-conf"]
    assert len(said) == 1 and f"{project}/project.conf" in said[0], said


@pytest.mark.parametrize("body", [b"", b"name: p\n", b"variables:\n  bga-jobserver-env: 'MYJOBS=-j'\n"])
def test_a_readable_conf_raises_no_check(tmp_path, body):
    checks = preflight.preflight(
        _project(tmp_path, body), ["bst", "build", "a.bst"], show=lambda *_: ([], None), host=lambda: HOST
    )
    assert not [c for c in checks if c["id"] == "jobserver-conf"]
