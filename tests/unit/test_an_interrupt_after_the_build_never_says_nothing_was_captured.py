"""UX-1826: an interrupt cut in the pool's stop, after the build, reaches `main` as `CaptureInterrupted`: stderr says
where the books are and names the teardown write the OS refused (its file and errno), never "Nothing was captured".
The real `run_traced_build` under `main`, an interrupt in the broker's stop and ENOSPC on one copy.
"""

import sys

import pytest

from tests.unit.test_an_interrupted_pool_stop_still_copies_the_books_out import _refuse, _Shim
from tests.unit.test_the_pool_owns_its_fds_from_open_to_close import STATUS, STEPS, _capture
from tools import bst_native_build_tracer as tracer


class _Analyzed(Exception):
    """`main` got past the interrupt's message to the analysis."""


def _run_main(tmp_path, monkeypatch, run):
    log = tmp_path / "build.log"
    log.write_text("[wrapper] INFO: Executing command: bst build a.bst\n")
    monkeypatch.setattr(tracer, "run_traced_build", run)

    def analyzed(*_args, **_kwargs):
        raise _Analyzed

    monkeypatch.setattr(tracer, "load_and_summarize", analyzed)
    out = tmp_path / "out.json"
    argv = ["bga-capture", "run", "--wrapped-log", str(log), str(tmp_path), str(out), "--", "bst", "build", "a.bst"]
    monkeypatch.setattr(sys, "argv", argv)
    return out


def _interrupted_in_the_brokers_stop(tmp_path, monkeypatch, refuse=None):
    real = tracer.run_traced_build

    def stop(*_args, **_kw):
        raise KeyboardInterrupt

    def run(*_args, **_kw):
        monkeypatch.setattr(tracer, "run_traced_build", real)
        monkeypatch.setattr(STEPS["broker"], "stop", stop)
        if refuse:
            _refuse(tmp_path, monkeypatch, refuse)
        out = {name: str(tmp_path / f"{name}.json") for name in STATUS}
        out |= {f"{name}_path": str(tmp_path / f"{name}.out") for name in ("jobserver_ledger", "jobserver_decisions")}
        return _capture(tmp_path, monkeypatch, _Shim(), invocation_log_path=str(tmp_path / "invocation_log.out"), **out)

    return run


def test_an_interrupt_in_the_stop_and_a_full_disk_name_the_file_and_the_errno(tmp_path, monkeypatch, capsys):
    out = _run_main(
        tmp_path, monkeypatch, _interrupted_in_the_brokers_stop(tmp_path, monkeypatch, "jobserver_ledger.out")
    )
    with pytest.raises(_Analyzed):
        tracer.main()
    err = capsys.readouterr().err
    assert "Nothing was captured" not in err, err
    assert str(out) in err and "jobserver_ledger.out" in err and "No space left on device" in err, err
    assert "errno 28" in err and "that book is short or absent" in err, err
    assert tracer.last_interrupt_status == 130


def test_an_interrupt_in_the_stop_with_no_refused_write_says_where_the_books_are(tmp_path, monkeypatch, capsys):
    out = _run_main(tmp_path, monkeypatch, _interrupted_in_the_brokers_stop(tmp_path, monkeypatch))
    with pytest.raises(_Analyzed):
        tracer.main()
    err = capsys.readouterr().err
    assert "Nothing was captured" not in err and "Interrupted (SIGINT). Analyzing" in err, err
    assert str(out) in err and "refused" not in err, err


def test_a_raw_log_refusal_with_a_refused_write_names_both(tmp_path, monkeypatch, capsys):
    fault = OSError(28, "No space left on device", str(tmp_path / "ledger.out"))

    def stopped(*_args, **_kw):
        raise tracer.CaptureInterrupted("interrupted", raw_log_refused="the scratch log was a FIFO", fault=fault)

    out = _run_main(tmp_path, monkeypatch, stopped)
    assert tracer.main() == 130
    err = capsys.readouterr().err
    assert "the scratch log was a FIFO" in err and "ledger.out" in err and "errno 28" in err, err
    assert str(out) in err and "Nothing was captured" not in err, err
