"""UX-1322: a build run through a wrapper script is captured; one that runs no `bst build` is refused.

A fake `bst` on PATH stands in for BuildStream: the wrapper reaches it through bga's `bst` shim,
which records the first `bst build` as `run_wrapped` records a direct one.
"""

import errno
import json
import os
import pathlib
import re
import stat
import subprocess
import sys
import time

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from bga import run_store
from tools import bga_snapshot, bst_run_wrapped
from tools import bst_native_build_tracer as tracer

FIRST_LINE = re.compile(r"^\[wrapper\]\[\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d{3}\] INFO: Executing command: (.*)$")


def _script(path: pathlib.Path, body: str) -> pathlib.Path:
    path.write_text("#!/bin/sh\n" + body)
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


@pytest.fixture
def project(tmp_path):
    bin_dir = tmp_path / "fakebin"
    bin_dir.mkdir()
    _script(bin_dir / "bst", 'echo "fake-bst $*"\n')
    proj = tmp_path / "proj"
    proj.mkdir()
    (proj / "project.conf").write_text("name: ux1322\n")
    _script(proj / "build.sh", 'echo wrapping\nbst show t.bst\nbst --max-jobs 3 --on-error continue build "$@"\n')
    _script(proj / "twice.sh", "bst build a.bst\nbst build b.bst\n")
    _script(proj / "nobst.sh", "echo no build here\nbst show t.bst\n")
    env = dict(os.environ, PATH=f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}")
    return proj, env


def test_the_first_line_is_the_inner_bst_argv(project, capsys):
    proj, env = project
    log = proj / "build.log"
    code = bst_run_wrapped.run_wrapper_command(str(proj), ["./build.sh", "t.bst"], str(log), env=env)
    assert code == 0
    lines = log.read_text().splitlines()
    assert FIRST_LINE.match(lines[0]).group(1) == "bst --max-jobs 3 --on-error continue build t.bst"
    assert any(line.endswith("INFO: fake-bst --max-jobs 3 --on-error continue build t.bst") for line in lines)
    assert not any("fake-bst show" in line for line in lines), "a non-build subcommand is passed through"
    assert lines[-1].endswith("INFO: Return code: 0")
    assert bst_run_wrapped.recorded_bst_argv(str(log)) == ["bst", "--max-jobs", "3", "--on-error", "continue"] + [
        "build",
        "t.bst",
    ]


def test_a_second_build_is_named_not_recorded(project, capsys):
    proj, env = project
    log = proj / "build.log"
    bst_run_wrapped.run_wrapper_command(str(proj), ["./twice.sh"], str(log), env=env)
    assert FIRST_LINE.match(log.read_text().splitlines()[0]).group(1) == "bst build a.bst"
    assert "b.bst" not in log.read_text()
    assert "1 more time(s)" in capsys.readouterr().err


LONG = "trap 'exit 0' INT\nwhile :; do echo filling; sleep 0.01; done\n"


def _deaf(project, body, limit, then="exit 0"):
    """A wrapper that ends in `then` whatever its build did, whose shim's log the kernel refuses past `limit` bytes."""
    proj, _env = project
    _script(proj.parent / "fakebin" / "bst", body)
    limited = f"import os, resource; resource.setrlimit(resource.RLIMIT_FSIZE, ({limit}, resource.RLIM_INFINITY)); "
    limited += "os.execvp('bst', ['bst', 'build', 't.bst'])"
    _script(proj / "deaf.sh", f'{sys.executable} -c "{limited}" 2>&1 | cat >&2\n{then}\n')
    return [str(proj / "deaf.sh")]


def _whole_log_size(project, body):
    proj, env = project
    _script(proj / "one.sh", "bst build t.bst\n")
    _script(proj.parent / "fakebin" / "bst", body)
    log = proj / "whole.log"
    bst_run_wrapped.run_wrapper_command(str(proj), ["./one.sh"], str(log), env=env)
    return log.stat().st_size


@pytest.mark.parametrize("body, stopped", [(LONG, True), ("echo one\n", False)])
def test_a_wrapper_deaf_to_its_builds_refused_log_does_not_pass_for_a_finished_one(project, capfd, body, stopped):
    """UX-2682: the refusal is in the shim's process; the wrapper's exit says 0."""
    proj, env = project
    log, limit = proj / "build.log", 2000
    if not stopped:  # inside its last line
        limit = _whole_log_size(project, body) - 10
    with pytest.raises(bst_run_wrapped.LogRefused) as raised:
        bst_run_wrapped.run_wrapper_command(str(proj), _deaf(project, body, limit), str(log), env=env)
    said = capfd.readouterr().err
    assert (raised.value.returncode, raised.value.stopped) == (0, stopped)
    assert ("was stopped" if stopped else "finished") + ": its log was refused" in said and "Traceback" not in said
    assert log.stat().st_size == limit


@pytest.mark.parametrize("cannot, why", [("write", errno.EFBIG), ("open", errno.ENOENT)])
def test_a_log_that_never_began_is_not_no_build_at_all(project, capfd, cannot, why):
    """Refused at its first line, for no lack of space, or not to be opened: neither build starts, and both are said."""
    proj, env = project
    log = proj / "gone" / "build.log" if cannot == "open" else proj / "build.log"
    with pytest.raises(bst_run_wrapped.LogRefused) as raised:
        bst_run_wrapped.run_wrapper_command(str(proj), _deaf(project, "echo ran\n", 5), str(log), env=env)
    said = capfd.readouterr().err
    assert raised.value.errno == why, "the shim's own reason, which says whether a disk was full"
    assert raised.value.stopped and "its log was refused" in said and "Traceback" not in said and "ran\n" not in said


@pytest.mark.parametrize("cut", [None, "stopped", "short"])
def test_a_signal_beside_a_refused_log_keeps_the_refusal(project, monkeypatch, cut):
    """The parent is interrupted once the shim has met the refusal: before its exit says so, or in the wrapper's next step."""
    proj, env = project
    scratch, marks = proj / "scratch" / "bst-shim", []

    def interrupted(_proc, _owner):
        for _ in range(1000):
            marks[:] = [name for name in os.listdir(scratch) if name.startswith(f"log-{cut}-")]
            told = cut != "stopped" or (proj / "early").exists()  # the build's own trap has looked for the mark
            if (marks or not cut) and told and (proj / "build.log").exists():
                break
            time.sleep(0.01)
        raise KeyboardInterrupt

    early = f'ls "{scratch}" | grep -q "^{bst_run_wrapped.LOG_STOPPED_NAME}" && : > "{proj}/early"; sleep 1; exit 0'
    body, limit = LONG.replace("exit 0", early), 2000
    if cut == "short":
        body, limit = "echo one\n", _whole_log_size(project, "echo one\n") - 10
    cmd = _deaf(project, body, limit if cut else "resource.RLIM_INFINITY", "sleep 5")
    monkeypatch.setattr(bst_run_wrapped, "wait_open", interrupted)
    with pytest.raises(KeyboardInterrupt) as raised:
        bst_run_wrapped.run_wrapper_command(
            str(proj), cmd, str(proj / "build.log"), env=env, shim_root=str(proj / "scratch")
        )
    assert getattr(raised.value.__cause__, "errno", None) == (errno.EFBIG if cut else None)
    assert (proj / "early").exists() == (cut == "stopped"), "made at the refusal, before the build is told to stop"


@pytest.mark.parametrize("then, code", [("exit 0", 1), ("exit 7", 7), (None, 1)])
def test_bga_wrap_does_not_exit_0_over_a_log_cut_short(project, then, code):
    """`then` is how the wrapper ends; with none, `bst` is wrapped itself and the limit is bga's own."""
    proj, env = project
    cmd = _deaf(project, LONG, 2000, then or "")
    code_of = "import resource, signal, sys; signal.signal(2, signal.default_int_handler); "
    if then is None:
        cmd = ["bst", "build", "t.bst"]
        code_of += "resource.setrlimit(resource.RLIMIT_FSIZE, (2000, resource.RLIM_INFINITY)); "
    code_of += (
        f"sys.path.insert(0, {str(REPO)!r}); from tools import bst_run_wrapped as b; sys.exit(b.main(sys.argv[1:]))"
    )
    done = subprocess.run(
        [sys.executable, "-c", code_of, str(proj), str(proj / "build.log"), "--", *cmd],
        env=env,
        capture_output=True,
        text=True,
    )
    assert done.returncode == code and "build.log is cut short" in done.stderr and "Traceback" not in done.stderr


@pytest.mark.parametrize("said_so", [True, False])
def test_a_second_build_no_record_can_name_still_runs(project, capfd, said_so):
    """Nor when its own stderr takes no write either."""
    proj, env = project
    second = "bst build b.bst" if said_so else 'bst build b.bst 2<"$0"'
    _script(
        proj / "full.sh",
        f'bst build a.bst\nmkdir "$(dirname "$(command -v bst)")/{bst_run_wrapped.MORE_BUILDS_NAME}"\n{second}\n',
    )
    assert bst_run_wrapped.run_wrapper_command(str(proj), ["./full.sh"], str(proj / "build.log"), env=env) == 0
    said = capfd.readouterr()
    assert "fake-bst build b.bst" in said.out
    assert ("`bst build b.bst` runs and is not captured" in said.err) == said_so


def test_the_shim_never_finds_itself(tmp_path):
    shim_dir = tmp_path / "shim"
    shim_dir.mkdir()
    bst_run_wrapped.write_bst_shim(str(shim_dir))
    real = tmp_path / "real"
    real.mkdir()
    _script(real / "bst", "true\n")
    assert bst_run_wrapped.find_real_bst(str(shim_dir), f"{shim_dir}{os.pathsep}{real}") == str(real / "bst")


def test_a_command_that_runs_no_bst_build_is_refused_in_one_line(project, capsys, monkeypatch):
    proj, env = project
    monkeypatch.setenv("PATH", env["PATH"])
    log = proj / "build.log"
    monkeypatch.setattr(sys, "argv", ["bst_run_wrapped", str(proj), str(log), "--", "./nobst.sh"])
    code = bst_run_wrapped.main()
    err = capsys.readouterr().err
    assert code == bst_run_wrapped.NO_BST_BUILD_EXIT
    refusal = [line for line in err.splitlines() if line.startswith("Error:")]
    assert refusal == [
        "Error: `./nobst.sh` exited 0 without running `bst build`, so there was no build to capture. "
        "bga records the first `bst build` a wrapper runs through `bst` on its PATH."
    ]
    assert "Traceback" not in err
    assert not log.exists()


def test_a_snapshot_with_no_bst_build_leaves_no_husk(project, capsys, monkeypatch):
    proj, _env = project
    monkeypatch.setattr(tracer, "main", lambda argv: bst_run_wrapped.NO_BST_BUILD_EXIT)
    monkeypatch.setenv("BGA_NO_PROGRESS", "1")  # undone at teardown: --no-progress writes os.environ
    code = bga_snapshot.main(["--project", str(proj), "--no-progress", "--", str(proj / "nobst.sh")])
    assert code == bst_run_wrapped.NO_BST_BUILD_EXIT
    assert run_store.list_snapshots(str(proj)) == []
    assert "Nothing was kept" in capsys.readouterr().err


def test_a_refused_patch_version_leaves_no_run_directory(project, capsys, monkeypatch):
    """UX-2231: the real tracer's refusal, its preflight reading a version `main`'s did not."""
    proj, env = project
    monkeypatch.setenv("PATH", env["PATH"])
    monkeypatch.setenv("BGA_NO_PROGRESS", "1")
    read = iter(["2.8.2", "2.8.3"])
    monkeypatch.setattr(tracer, "bst_patch_preflight", lambda cmd, env, cwd=None: (list(cmd), next(read)))
    flags = ["--project", str(proj), "--no-progress", "--jobserver", "2", "--bst-patch", "jobserver"]
    code = bga_snapshot.main([*flags, "--", "bst", "build", "t.bst"])
    lines = capsys.readouterr().err.splitlines()
    assert code == bst_run_wrapped.NO_BST_BUILD_EXIT
    assert lines[-1] == tracer.BST_PATCH_CHANGED.format("2.8.2", "2.8.3")
    assert run_store.list_snapshots(str(proj)) == []
    bga_snapshot.main(["--project", str(proj), "--list", "--format", "json"])
    assert json.loads(capsys.readouterr().out)["snapshots"] == []


@pytest.mark.parametrize(
    "writes_log, status, kept",
    [(False, 2, False), (True, 2, True), (False, 130, True)],
    ids=["refused-before-any-build", "bst-exited-2", "interrupted-before-the-build"],
)
def test_a_bst_command_keeps_its_directory_unless_refused(project, capsys, monkeypatch, writes_log, status, kept):
    proj, env = project
    monkeypatch.setenv("PATH", env["PATH"])
    monkeypatch.setenv("BGA_NO_PROGRESS", "1")

    def stand_in(argv):
        if writes_log:
            log = pathlib.Path(argv[argv.index("--wrapped-log") + 1])
            log.write_text("[wrapper][2026-10-03 14:48:15,759] INFO: Executing command: bst build t.bst\n")
        print("bga: nothing was captured", file=sys.stderr)
        return status

    monkeypatch.setattr(tracer, "main", stand_in)
    code = bga_snapshot.main(["--project", str(proj), "--no-progress", "--", "bst", "build", "t.bst"])
    err = capsys.readouterr().err
    assert code == status
    assert len(run_store.list_snapshots(str(proj))) == int(kept)
    if not kept:
        assert err.splitlines()[-1] == "bga: nothing was captured"
        assert "Re-run with --diagnose" not in err


def test_a_wrapper_with_a_jobserver_is_refused_before_the_hook_compiles(project, capsys, monkeypatch):
    proj, _env = project

    def compile_hook(_dir):
        raise AssertionError("the hook compiled before the refusal")

    monkeypatch.setattr(tracer, "compile_hook", compile_hook)
    code = tracer.main(["run", "--jobserver", "4", str(proj), str(proj / "p2.json"), "--", "./build.sh"])
    assert code == bst_run_wrapped.NO_BST_BUILD_EXIT
    assert capsys.readouterr().err.startswith("Error: --jobserver needs the `bst` command itself")


def test_the_readers_after_the_build_get_the_inner_bst_argv(project, monkeypatch):
    """The run directory's `bst show` replays the inner build's options, not the wrapper's (none)."""
    proj, _env = project
    inner = "bst -o arch x86_64 --on-error continue build t.bst"

    def fake_build(project_dir, cmd, raw_log_path, wrapped_log_path=None, **_kwargs):
        open(raw_log_path, "w").close()
        with open(wrapped_log_path, "w", encoding="utf-8") as handle:
            handle.write(f"[wrapper][2026-10-03 14:48:15,759] INFO: Executing command: {inner}\n")
        return 0

    seen = {}

    def fake_extract(*_args, bst_global_options=None, **_kwargs):
        seen["options"] = bst_global_options
        raise RuntimeError("stop after the read under test")

    monkeypatch.setattr(tracer, "run_traced_build", fake_build)
    monkeypatch.setattr("tools.bst_extract_run.extract_run", fake_extract)
    argv = ["run", "--wrapped-log", str(proj / "build.log"), "--run-dir", str(proj / "run"), "--json"]
    tracer.main([*argv, str(proj), str(proj / "p2.json"), "--", "./build.sh", "t.bst"])
    assert seen["options"] == ["-o", "arch", "x86_64", "--on-error", "continue"]


def test_the_closing_hint_repeats_the_wrapper(tmp_path):
    from bga.findings import compute_next_steps
    from bga.ingest.models import AnalysisResult

    snapshot = tmp_path / ".bga" / "runs" / "20261003T144815Z"
    (snapshot / "run").mkdir(parents=True)
    (snapshot / "capture-context.txt").write_text(f"project={tmp_path}\ncommand=./build.sh groups/all.bst\n")
    result = AnalysisResult(run_id="r", total_duration_us=1)
    result.run_instance = {"run_dir": str(snapshot / "run"), "targets": ["groups/all.bst"]}
    step = next(s for s in compute_next_steps(result) if s["id"] == "measure-again")
    assert step["argv"] == ["bga", "snapshot", "--", "./build.sh", "groups/all.bst"]
    (snapshot / "capture-context.txt").write_text("command=bst --on-error continue build groups/all.bst\n")
    step = next(s for s in compute_next_steps(result) if s["id"] == "measure-again")
    assert step["argv"] == ["bga", "snapshot", "--", "bst", "build", "groups/all.bst"]
