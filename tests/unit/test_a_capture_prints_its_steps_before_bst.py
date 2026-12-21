"""UX-2354 track A: a jobserver capture prints one line at bst's exec naming each step before it, its seconds and
where its binary came from, and the probe workflow installs the prebuilt wheel so none of them is `cc`."""

import os
import pathlib
import re
import subprocess

import pytest

from tests.unit.test_a_wheel_carries_its_hook_prebuilt_or_compiles_it import stamped  # noqa: F401
from tools import bst_native_build_tracer as tracer
from tools.native_trace import prebuilt as native_prebuilt

REPO = pathlib.Path(__file__).resolve().parents[2]
LINE = re.compile(r"^bga head: (?P<steps>.*); total (?P<total>[\d.]+)s$", re.M)


def _stub_shim(monkeypatch):
    monkeypatch.setattr(tracer, "install_bwrap_shim", lambda d: "/usr/bin/bwrap")
    monkeypatch.setattr(tracer, "write_bwrap_shim", lambda d: os.path.join(d, "bwrap"))
    monkeypatch.setattr(tracer, "probe_bwrap_shim", lambda p: None)


def _capture(tmp_path, monkeypatch, capsys):
    """A real `run_traced_build` at `--jobserver 8`; the (cc argv list, the stderr read at bst's exec)."""
    project = tmp_path / "proj"
    project.mkdir()
    _stub_shim(monkeypatch)
    tracer._HEAD.clear()
    compiles, seen = [], {}
    real_run = subprocess.run

    def spy_run(argv, *args, **kwargs):
        if "-o" in argv and argv[-1:] != ["--version"]:
            compiles.append(argv)
            open(argv[argv.index("-o") + 1], "wb").close()
            return subprocess.CompletedProcess(argv, 0, "", "")
        return real_run(argv, *args, **kwargs)

    def fake_popen(cmd, cwd=None, env=None, **kw):
        seen["err"] = capsys.readouterr().err
        return type("P", (), {"wait": lambda self: 0})()

    monkeypatch.setattr(tracer.subprocess, "run", spy_run)
    monkeypatch.setattr(tracer.subprocess, "Popen", fake_popen)
    capsys.readouterr()
    tracer.run_traced_build(str(project), ["bst", "build", "x.bst"], str(tmp_path / "raw.log"), jobserver=8)
    assert "err" in seen, "the fake Popen never ran"
    return compiles, seen["err"]


def _steps(err):
    (line,) = LINE.findall(err)
    return {
        name: (how, float(sec))
        for name, how, sec in (re.fullmatch(r"(\S+) (\S+) ([\d.]+)s", s).groups() for s in line[0].split(", "))
    }


def test_a_stamped_prebuilt_directory_runs_no_cc_and_the_line_says_prebuilt(stamped, tmp_path, monkeypatch, capsys):  # noqa: F811
    compiles, err = _capture(tmp_path, monkeypatch, capsys)
    assert compiles == [], f"the prebuilt wheel is stamped, yet cc ran: {compiles}"
    steps = _steps(err)
    assert {name: how for name, (how, _) in steps.items()} == {
        "hook": "prebuilt",
        "token": "prebuilt",
        "jsgate": "prebuilt",
    }


def test_without_the_directory_the_line_says_compiled(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(native_prebuilt, "PREBUILT_DIR", str(tmp_path / "absent"))
    monkeypatch.setattr(native_prebuilt, "compiler", lambda environ=None: (["cc"], None))
    compiles, err = _capture(tmp_path, monkeypatch, capsys)
    assert len(compiles) == 3, compiles
    assert {name: how for name, (how, _) in _steps(err).items()} == {
        "hook": "compiled",
        "token": "compiled",
        "jsgate": "compiled",
    }


def test_the_line_is_one_and_comes_before_bst_execs(stamped, tmp_path, monkeypatch, capsys):  # noqa: F811
    _compiles, err = _capture(tmp_path, monkeypatch, capsys)
    assert len(LINE.findall(err)) == 1
    steps = _steps(err)
    assert float(LINE.search(err)["total"]) == pytest.approx(sum(sec for _, sec in steps.values()), abs=0.02)


def test_the_show_is_a_step_with_its_seconds(tmp_path, monkeypatch):
    tracer._HEAD.clear()
    monkeypatch.setattr(tracer, "read_jobserver_bst_show", lambda project_dir, cmd: (4, {}, {}, {}, {}, {}))
    assert tracer.read_jobserver_metadata_for_build(str(tmp_path), ["bst", "build", "x"], 8)[0] == 4
    assert [(name, how) for name, _, how in tracer._HEAD] == [("show", "before")]
    tracer._HEAD.clear()
    tracer.read_jobserver_metadata_for_build(str(tmp_path), ["bst", "build", "x"], None)
    assert tracer._HEAD == [], "no jobserver, no show, no step"


def test_the_shim_self_test_is_a_step(tmp_path):
    shim = tmp_path / "bwrap"
    shim.write_text("#!/bin/sh\necho bga-shim-ok\n")
    shim.chmod(0o755)
    tracer._HEAD.clear()
    tracer.probe_bwrap_shim(str(shim))
    assert [(name, how) for name, _, how in tracer._HEAD] == [("selftest", "before")]
    tracer._HEAD.clear()


def test_the_probe_workflow_installs_the_prebuilt_wheel():
    text = (REPO / ".github" / "workflows" / "codspeed-probe.yml").read_text()
    code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    assert re.search(r"BGA_HOOK=prebuilt pip wheel\b", code), "the probe must build the prebuilt wheel"
    assert not re.search(r"pip install\b.*\s-e\s", code), (
        "a source install compiles the token helper and gate before bst"
    )


def test_the_arms_script_copies_the_line_into_each_row(tmp_path):
    script = (REPO / "examples" / "11-serial-giant" / "graviton_arms.sh").read_text()
    (assign,) = [ln for ln in script.splitlines() if ln.lstrip().startswith("steps=$(")]
    log = tmp_path / "off-1.log"
    log.write_text(
        "0.1 other line\n1.9 bga head: hook prebuilt 0.00s, show before 1.40s; total 1.40s\n2.0 INFO START Build\n"
    )
    done = subprocess.run(
        ["sh", "-c", assign.split("  #")[0] + '\necho "$steps"'],
        env={"OUT": str(tmp_path), "arm": "off", "i": "1", "PATH": os.environ["PATH"]},
        capture_output=True,
        text=True,
        check=True,
    )
    assert done.stdout.strip() == "bga head: hook prebuilt 0.00s, show before 1.40s; total 1.40s"
    assert 'giant-peak $p $js ${steps:-' in script, "the row must carry the steps"
