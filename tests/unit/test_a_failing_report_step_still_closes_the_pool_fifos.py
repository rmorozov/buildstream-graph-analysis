"""UX-1462 review 5: `run_traced_build`'s teardown closes every pool FIFO fd - the vault, each build
proxy, each admission proxy - whether its report steps return or raise, and the error a step raised
is the one the caller sees, a close error behind it a note on it (UX-1511). The real tracer, two
elements under admission; the fds counted after.
"""

import errno
import os
import stat

import pytest

from tests.unit.test_the_pool_owns_its_fds_from_open_to_close import refuse_a_dump
from tools import bst_native_build_tracer as tracer


def _fifo_fds():
    fds = set()
    for name in os.listdir("/proc/self/fd"):
        try:
            if stat.S_ISFIFO(os.fstat(int(name)).st_mode) and not os.readlink(f"/proc/self/fd/{name}").startswith(
                "pipe:"
            ):
                fds.add(int(name))
        except OSError:
            continue
    return fds


def _run(tmp_path, monkeypatch, **paths):
    monkeypatch.setenv("BGA_ADMISSION", "1")
    monkeypatch.setattr(tracer, "compile_hook", lambda d: None)
    monkeypatch.setattr(tracer, "compile_token", lambda d: None)
    monkeypatch.setattr(tracer, "compile_jsgate", lambda d: None)
    monkeypatch.setattr(tracer, "install_bwrap_shim", lambda d: "/usr/bin/bwrap")
    monkeypatch.setattr(tracer, "write_bwrap_shim", lambda d: os.path.join(d, "bwrap"))
    monkeypatch.setattr(tracer, "probe_bwrap_shim", lambda p: None)
    monkeypatch.setattr(tracer, "read_cached_build_log", lambda argv, project_dir: None)
    monkeypatch.setattr(
        tracer.subprocess, "Popen", lambda cmd, cwd=None, env=None, **kw: type("P", (), {"wait": lambda self: 0})()
    )
    project = tmp_path / "proj"
    project.mkdir()
    tracer.run_traced_build(
        str(project),
        ["bst", "build", "all.bst"],
        str(tmp_path / "trace.log"),
        jobserver=4,
        element_kinds={"leaf-a.bst": "cmake", "giant.bst": "cmake"},
        element_deps={"leaf-a.bst": [], "giant.bst": []},
        **paths,
    )


@pytest.mark.parametrize("path", [None, "jobserver_status_path", "broker_status_path", "admission_status_path"])
def test_every_pool_fifo_is_closed_after_the_tracer_returns_or_raises(tmp_path, monkeypatch, path):
    before = _fifo_fds()
    if path is None:
        _run(tmp_path, monkeypatch)
    else:
        with pytest.raises(OSError) as raised:
            refuse_a_dump(monkeypatch, str(tmp_path / path))
            _run(tmp_path, monkeypatch, **{path: str(tmp_path / path)})
        assert raised.value.errno == errno.ENOSPC, "the report step's own error, not the teardown's"
    assert _fifo_fds() - before == set(), "a pool FIFO fd outlived the tracer"


def test_a_close_error_behind_a_failing_step_is_a_note_on_the_steps_own(tmp_path, monkeypatch):
    """UX-1494 item 3, UX-1511: the FIFO unlink raising under ENOSPC neither replaces it nor skips a close."""
    before, real = _fifo_fds(), os.remove

    def remove(path, *args, **kwargs):
        if os.path.basename(str(path)) == "jobserver":
            raise PermissionError(errno.EACCES, "unlink refused", str(path))
        return real(path, *args, **kwargs)

    monkeypatch.setattr(os, "remove", remove)
    with pytest.raises(OSError) as raised:
        refuse_a_dump(monkeypatch, str(tmp_path / "status"))
        _run(tmp_path, monkeypatch, jobserver_status_path=str(tmp_path / "status"))
    assert raised.value.errno == errno.ENOSPC, "the report step's own error, not the teardown's"
    assert any("unlink refused" in note for note in getattr(raised.value, "__notes__", [])), "the close error is kept"
    assert _fifo_fds() - before == set(), "a pool FIFO fd outlived the tracer"
