"""UX-2611: `BGA_ADMISSION=1` with a pool asked for is refused in one line, before `bst` runs or a byte is written, by
the capture, the snapshot and the doctor; an inherited admission FIFO never reaches bst; a missing `--plan` still
starts the Broker."""

import json
import os

import pytest

from tests.unit.test_the_preflight_names_each_pilot_hazard_once import HOST
from tools import bga_snapshot, jobserver_preflight
from tools import bst_native_build_tracer as tracer

LINE = (
    "bga: BGA_ADMISSION=1 was removed (UX-2611): it could hang and was slower than --jobserver auto alone; unset "
    "it (without --plan, --bst-patch jobserver gives one pool over builders and recipes); nothing was captured\n"
)
INHERITED = ("BST_TRACE_ADMISSION_POOL", "BST_TRACE_ADMISSION_BROKER_DIR")
FAKE_BST = """#!/bin/sh
echo "$@" >> "$FAKE_CALLS"
case "$1" in
  show) printf 'core.bst\\037make\\037\\037\\037\\037\\036' ;;
  build)
    env > "$FAKE_ENV"
    row='pid=2 ppid=1 ts=%s element=core.bst'
    printf "START $row cmd=make\\nEND $row utime=0.1 stime=0.0 maxrss_kb=1000 cmd=make\\n" 1.0 2.0 \\
      >> "$BST_TRACE_BIND_SRC/trace.log" ;;
esac
"""


class World:
    """A project, an output directory and a `bst` first on PATH that logs each call and its build's environment."""

    def __init__(self, root, monkeypatch):
        self.root, self.project, self.out = root, root / "proj", root / "out"
        self.calls, self.env = root / "calls", root / "env"
        for directory in (self.project, self.out, root / "bin", root / "home"):
            directory.mkdir()
        (self.project / "project.conf").write_text("name: p\nmin-version: 2.0\n")
        bst = root / "bin" / "bst"
        bst.write_text(FAKE_BST)
        bst.chmod(0o755)
        monkeypatch.setenv("PATH", f"{bst.parent}{os.pathsep}{os.environ['PATH']}")
        monkeypatch.setenv("HOME", str(root / "home"))
        monkeypatch.setenv("FAKE_CALLS", str(self.calls))
        monkeypatch.setenv("FAKE_ENV", str(self.env))
        monkeypatch.delenv("BGA_ADMISSION", raising=False)
        for name in ("compile_hook", "compile_token", "compile_jsgate", "probe_bwrap_shim"):
            monkeypatch.setattr(tracer, name, lambda *a, **k: None)
        monkeypatch.setattr(tracer, "install_bwrap_shim", lambda directory: "/usr/bin/bwrap")
        monkeypatch.setattr(tracer.native_prebuilt, "find", lambda name: None)

    def files(self):
        return sorted(str(path.relative_to(self.root)) for path in self.root.rglob("*"))

    def capture(self, *flags):
        argv = ["run", *flags, str(self.project), str(self.out / "cap.json"), "--", "bst", "build", "core.bst"]
        return tracer.main(argv)

    def build_env(self):
        return dict(line.split("=", 1) for line in self.env.read_text().splitlines() if "=" in line)


@pytest.fixture
def world(tmp_path, monkeypatch):
    return World(tmp_path, monkeypatch)


@pytest.mark.parametrize(
    "flags",
    [["--jobserver", "4"], ["--jobserver", "4", "--plan", "p.json"], ["--jobserver", "4", "--bst-patch", "jobserver"]],
    ids=["auto", "plan", "patch"],
)
def test_the_capture_refuses_it_before_bst_and_before_any_file(world, monkeypatch, capsys, flags):
    monkeypatch.setenv("BGA_ADMISSION", "1")
    before = world.files()
    assert world.capture(*flags) == 2
    assert capsys.readouterr().err == LINE
    assert world.files() == before, "no output file, no scratch, no `bst` called"


@pytest.mark.parametrize(("value", "jobserver"), [("0", True), ("", True), ("1", False), ("0", False)])
def test_any_other_capture_runs_and_no_admission_name_reaches_bst(world, monkeypatch, value, jobserver):
    monkeypatch.setenv("BGA_ADMISSION", value)
    for name in INHERITED:
        monkeypatch.setenv(name, "/dead/pool")  # an outer capture's, or a shell's
    assert world.capture(*(["--jobserver", "4"] if jobserver else [])) == 0
    env = world.build_env()
    assert not set(INHERITED) & set(env)
    assert ("BST_TRACE_JOBSERVER" in env) is jobserver


def test_the_snapshot_refuses_it_before_bst_and_before_its_config(world, monkeypatch, capsys):
    monkeypatch.setenv("BGA_ADMISSION", "1")
    before = world.files()
    argv = [
        "--project",
        str(world.project),
        "--trace-spine",
        "off",
        "--jobserver",
        "auto",
        "--",
        "bst",
        "build",
        "x.bst",
    ]
    assert bga_snapshot.main(argv) == 2
    assert capsys.readouterr().err == LINE
    assert world.files() == before, "no config, no run directory, no `bst --version`"


def test_a_snapshot_with_no_pool_is_past_the_refusal(world, monkeypatch, capsys):
    monkeypatch.setenv("BGA_ADMISSION", "1")
    monkeypatch.setattr(bga_snapshot, "why_the_build_cannot_start", lambda command: "the next gate")
    assert (
        bga_snapshot.main(["--project", str(world.project), "--jobserver", "off", "--", "bst", "build", "x.bst"]) == 2
    )
    assert capsys.readouterr().err.splitlines()[-1] == "the next gate"


@pytest.mark.parametrize("elements", [[], None], ids=["loaded", "unloaded"])
@pytest.mark.parametrize("value", ["1", "0"])
def test_the_doctor_fails_it_with_the_captures_line(world, monkeypatch, value, elements):
    monkeypatch.setenv("BGA_ADMISSION", value)
    checks = jobserver_preflight.preflight(
        str(world.project), show=lambda *_: (elements, "unreadable"), host=lambda: HOST
    )
    said = [(check["status"], check["summary"] + "\n") for check in checks if check["id"] == "jobserver-admission"]
    assert said == ([("fail", LINE)] if value == "1" else [])


def test_a_missing_plan_still_starts_the_broker(world, monkeypatch):
    (world.out / "cap.json.admission_status.json").write_text('{"pool_size": 9}')  # an earlier run's
    assert world.capture("--jobserver", "4", "--plan", str(world.root / "missing.json")) == 0
    status = json.loads((world.out / "cap.json.jobserver_broker_status.json").read_text())
    assert status["elements_in_plan"] == 0, status
    report = json.loads((world.out / "cap.json").read_text())
    assert (report["jobserver_admission_pool"], report["jobserver_admission_wait_by_element"]) == (None, {})


def test_a_real_plans_slack_reaches_the_broker(world):
    plan = world.root / "plan.json"
    plan.write_text(json.dumps({"elements": {"slack": {"core.bst": 5, "base.bst": 2}}}))
    assert world.capture("--jobserver", "4", "--plan", str(plan)) == 0
    status = json.loads((world.out / "cap.json.jobserver_broker_status.json").read_text())
    assert status["elements_in_plan"] == 2, status
