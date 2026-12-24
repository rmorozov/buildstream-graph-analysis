"""UX-1322: a build run through a wrapper script is captured; one that runs no `bst build` is refused.

A fake `bst` on PATH stands in for BuildStream: the wrapper reaches it through bga's `bst` shim,
which records the first `bst build` as `run_wrapped` records a direct one.
"""

import errno
import json
import os
import pathlib
import re
import signal
import stat
import subprocess
import sys
import threading
import time

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from bga import run_store
from tests.capture_cells import FULL_LOG, KEEPER, Cell, tagged, until
from tools import bga_snapshot, bst_run_wrapped, capture_owner, process_tree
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
    [(False, 2, False), (True, 2, True), (False, 130, False)],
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


RAISED = {
    "SystemExit": SystemExit(2),
    "OSError": OSError(28, "No space left on device"),
    "KeyboardInterrupt": KeyboardInterrupt(),
}


def _snapshot(project, monkeypatch, capture, *flags):
    proj, env = project
    monkeypatch.setenv("PATH", env["PATH"])
    monkeypatch.setenv("BGA_NO_PROGRESS", "1")
    if capture is not None:
        monkeypatch.setattr(tracer, "main", capture)
    try:
        code = bga_snapshot.main(["--project", str(proj), "--no-progress", *flags, "--", "bst", "build", "t.bst"])
    except (SystemExit, OSError, KeyboardInterrupt) as error:
        code = error
    return code, list((proj / ".bga" / "runs").glob("*")) if (proj / ".bga" / "runs").exists() else []


@pytest.mark.parametrize("started", [False, True], ids=["before a build", "after it"])
@pytest.mark.parametrize("name", RAISED)
def test_a_capture_that_raises_keeps_its_directory_only_for_a_build(project, monkeypatch, name, started):
    """UX-2552; UX-2802: an interrupt too."""

    def capture(argv):
        if started:
            log = pathlib.Path(argv[argv.index("--wrapped-log") + 1])
            log.write_text("[wrapper][2026-10-03 14:48:15,759] INFO: Executing command: bst build t.bst\nbuilding\n")
        raise RAISED[name]

    _code, kept = _snapshot(project, monkeypatch, capture)
    assert len(kept) == int(started), kept


def test_a_hook_that_will_not_compile_leaves_no_run_directory(project, monkeypatch, capsys):
    def compile_hook(_where):
        raise tracer.TraceError("cc: no such compiler")

    monkeypatch.setattr(tracer, "compile_hook", compile_hook)
    code, kept = _snapshot(project, monkeypatch, None)
    said = capsys.readouterr().err
    assert (code, kept) == (1, []) and "no such compiler" in said and "--diagnose" not in said


def test_an_unreadable_auth_override_leaves_no_run_directory(project, monkeypatch, capsys):
    override = ("--jobserver", "2", "--jobserver-auth-override", "@/nonexistent")
    code, kept = _snapshot(project, monkeypatch, None, *override)
    assert getattr(code, "code", code) == 2 and kept == [], (code, kept)
    assert "/nonexistent" in capsys.readouterr().err


def test_a_bst_that_cannot_be_started_leaves_no_run_directory(project, monkeypatch):
    """Its log is there, and ends at the clock."""

    def refused(*_args, **_more):
        raise OSError(7, "Argument list too long")

    monkeypatch.setattr(bst_run_wrapped, "start_build", refused)
    for name in ("compile_hook", "compile_token", "compile_jsgate", "probe_bwrap_shim"):
        monkeypatch.setattr(tracer, name, lambda _where: None)
    monkeypatch.setattr(tracer, "install_bwrap_shim", lambda _where: "/usr/bin/bwrap")
    monkeypatch.setattr(tracer, "write_bwrap_shim", lambda where: os.path.join(where, "bwrap"))
    code, kept = _snapshot(project, monkeypatch, None)
    assert code != 0 and kept == [], (code, kept)


def test_a_build_whose_log_and_report_were_refused_keeps_its_directory(tmp_path):
    """The log ends at the clock as one of no build does; `bst` was started."""
    patch = (
        FULL_LOG + "def no(*_a, **_k): raise OSError(28, 'No space left on device')\nt._dump_report = no\n"
    ).replace("self.lines > 4", "self.lines > 2")
    with Cell(tmp_path, drive="snapshot", patch=patch, CELL_SECONDS="0.2") as cell:
        cell.start()
        assert cell.wait() == 1 and cell.mark.exists(), cell.said()
        [kept] = (cell.project / ".bga" / "runs").glob("*")
        assert "bga-clocks start" in (kept / "build.log").read_text().splitlines()[-1]


def test_a_wrapper_whose_log_was_never_opened_leaves_none(tmp_path):
    away = '#!/bin/sh\nmv "$PWD/.bga/runs" "$PWD/away"\nbst build core.bst\nmv "$PWD/away" "$PWD/.bga/runs"\n'
    patch = "def no(*_args, **_more): raise OSError(28, 'No space left on device')\nt._dump_report = no\n"
    with Cell(tmp_path, drive="snapshot", wrapper=away, patch=patch) as cell:
        cell.start()
        assert cell.wait() == 1 and "was not started: its log was refused" in cell.said()
        assert not cell.mark.exists() and list((cell.project / ".bga" / "runs").iterdir()) == []


def test_a_wrapper_whose_log_was_refused_keeps_its_directory(tmp_path):
    patch = """
def gone(_project, _cmd, log, **_more):
    with open(log, "w") as handle:
        handle.write("bga-clocks start\\n")
    t.capture_owner.current().began = True
    raise t.LogRefused(OSError(28, "No space left on device"), 0, stopped=True)
def no(*_args, **_more):
    raise OSError(28, "No space left on device")
t.run_wrapper_command, t._dump_report = gone, no
"""
    with Cell(tmp_path, drive="snapshot", wrapper="#!/bin/sh\n", patch=patch) as cell:
        cell.start()
        assert cell.wait() == 1, cell.said()
        assert list((cell.project / ".bga" / "runs").glob("*/build.log"))


def _nested(cell, depth: int, wrapped: bool, under: str = "") -> pathlib.Path:
    """`cell`'s script runs a capture of a script, `depth` of them, round one `bst build`; the innermost log."""
    inner = "bst build core.bst"
    for level in range(depth):
        script = cell.where / f"level{level}.sh"
        script.write_text(f"#!/bin/sh\n{inner}\n")
        script.chmod(0o755)
        command = str(script) if wrapped or level else inner
        log = f"--wrapped-log {cell.where}/log{level}"
        out = f"{cell.where}/out{level}.json"
        inner = f"{under} {sys.executable} {cell.where}/driver.py run {log} {cell.project} {out} -- {command}"
    (cell.project / "wrapper.sh").write_text(f"#!/bin/sh\n{inner}\n")
    return cell.where / "log0"


@pytest.mark.parametrize("depth, wrapped", [(1, False), (1, True), (3, True)], ids=["direct", "wrapped", "three deep"])
def test_a_capture_inside_a_capture_builds_once_and_both_hold_it(tmp_path, depth, wrapped):
    """UX-2531: each shim took the other for the real `bst`, for ever."""
    with Cell(tmp_path, wrapper="", CELL_SECONDS="0.5") as cell:
        _nested(cell, depth, wrapped)
        cell.start()
        cell.built()
        bst = pathlib.Path(f"/proc/{until(pathlib.Path(f'{cell.mark}.core.bst').read_text)}/environ").read_bytes()
        shims = depth + 1 if wrapped else 1
        assert bst.count(bst_run_wrapped.SHIM_MARK_ENV.encode()) == shims, (
            "a capture's stop knows its `bst` by its mark"
        )
        assert cell.wait() == 0, cell.said()[-3000:]
        logs = [cell.log, *(cell.where / f"log{level}" for level in range(depth))]
        for log in logs:
            text = log.read_text()
            assert text.count("fake build started") == 1 == text.count("Executing command: bst build core.bst"), log
            assert text.count("Return code: ") == 1 == text.count("bga-clocks start"), (log, text)
        assert cell.left() == {}


#: The stop of each capture tells its recorded builds past the span in which two signals are one Ctrl-C.
LATE = """
from tools import bst_run_wrapped as w
tell = w._Stop.tell
w._Stop.tell = lambda self: (time.sleep(1.3), tell(self))
"""


def test_one_ctrl_c_reaches_the_bst_of_a_capture_inside_a_capture_once(tmp_path):
    """A second one, to `bst` or to a capture that logs it, asks for the stop at once."""
    with Cell(tmp_path, wrapper="", patch=LATE, CELL_STOP_S="4") as cell:
        _nested(cell, 1, True)
        bst = cell.where / "bin" / "bst"
        told = "signal.signal(2, lambda *_: (stop.append(1), open(mark + '.told', 'a').write('x')))"
        text = bst.read_text().replace("signal.signal(2, lambda *_: stop.append(1))", told, 1)
        bst.write_text(text)
        assert told in text
        cell.start()
        cell.built()
        cell.kill(2)
        assert cell.wait() == 130
        assert cell.ended() == "stopped" and cell.left() == {} and "interrupted again" not in cell.said()
        assert pathlib.Path(f"{cell.mark}.told").read_text() == "x"


def test_a_capture_inside_a_capture_finds_the_real_bwrap(tmp_path, monkeypatch):
    """The outer shim run by the inner one read the inner one's environment and ran itself, once a sandbox, for ever."""
    outer, inner, real = (tmp_path / name for name in ("outer", "inner", "real"))
    for where in (outer, inner, real):
        where.mkdir()
    _script(real / "bwrap", "echo real\n")
    tracer.write_bwrap_shim(str(outer))
    monkeypatch.setenv("PATH", f"{outer}{os.pathsep}{real}")
    assert tracer.install_bwrap_shim(str(inner)) == str(real / "bwrap")
    monkeypatch.setenv("PATH", str(outer))
    with pytest.raises(tracer.TraceError, match="no real bwrap found"):
        tracer.install_bwrap_shim(str(inner))


@pytest.mark.parametrize("wrapped", [False, True], ids=["direct", "wrapped"])
@pytest.mark.parametrize("under", ["timeout 600", "setsid -w"])
def test_a_capture_in_a_group_of_its_own_is_told_too(tmp_path, under, wrapped):
    """`timeout` leaves the script's group, so the group's SIGINT passes it by."""
    with Cell(tmp_path, wrapper="", CELL_SECONDS="50") as cell:
        _nested(cell, 1, wrapped, under)
        cell.start()
        cell.built()
        cell.kill(2)
        assert cell.wait() == 130
        assert cell.ended() == "stopped" and cell.left() == {}


def _step(seconds: int) -> str:
    """A step that says itself that it runs: dash loses the SIGINT that comes as it starts one (UX-2804)."""
    return f"sh -c ': > $CELL_MARK.step; exec sleep {seconds}'\n"


@pytest.mark.parametrize("wrapped, build", [(True, True), (True, False), (False, True)])
@pytest.mark.parametrize(
    "behind, under",
    [(False, "timeout 600"), (True, "timeout 600"), (True, "")],  # GNU `timeout` gives SIGINT its default back
    ids=["waited for", "in the background", "in the background, SIGINT ignored"],
)
def test_one_ctrl_c_reaches_a_capture_whose_bst_no_shim_records(tmp_path, wrapped, build, behind, under):
    """Before its `bst build`, or over a `bst` by its path; in a group of its own."""
    with Cell(tmp_path, wrapper="", CELL_SECONDS="50") as cell:
        _nested(cell, 1, wrapped, under)
        path = f"{cell.where}/bin/bst build core.bst"
        script, outer = cell.where / "level0.sh", cell.project / "wrapper.sh"
        script.write_text("#!/bin/sh\n" + (f"{path}\n" if build else _step(500)))
        text = outer.read_text().replace("-- bst build core.bst", f"-- {path}")
        outer.write_text(text.rstrip("\n") + (" &\nwait\n" if behind else "\n"))
        cell.start()
        cell.built(".core.bst" if build else ".step")
        # a SIGINT as `sh` forks its step waits for that step, one capture or two
        until(lambda: build or any(line.startswith("sleep 500") for line in tagged(cell.tag).values()))
        cell.kill(2)
        assert cell.wait() == 130 and cell.left() == {}
        assert cell.ended() == ("stopped" if build else ""), cell.said()


@pytest.mark.parametrize("why", ["on purpose", "in the background"])
def test_a_script_that_ignores_ctrl_c_ends_its_step(tmp_path, why):
    """In a capture's script that waits for it; or in the background, with no capture around it."""
    trap = "trap '' INT\n" if why == "on purpose" else ""
    step = f"#!/bin/sh\n{trap}sh -c ': > $CELL_MARK.step; sleep 3; : > $CELL_MARK.over'\n"
    with Cell(tmp_path, wrapper=step) as cell:
        if trap:
            _nested(cell, 1, True)
            (cell.where / "level0.sh").write_text(step)
        cell.start(preexec_fn=None if trap else lambda: signal.signal(signal.SIGINT, signal.SIG_IGN))
        cell.built(".step")
        cell.kill(2 if trap else 15)
        cell.wait()
        assert pathlib.Path(f"{cell.mark}.over").exists(), cell.said()


LOADING = {
    "direct": (None, ""),
    "under its keeper": (None, KEEPER),
    "in a script": ("bst build core.bst &\nwait\n", ""),
    "by its path": ("../bin/bst build core.bst\n", ""),
    "by its path, behind": ("../bin/bst build core.bst &\nwait\n", ""),
    "by its path, in a group of its own": ("set -m; ../bin/bst build core.bst &\nwait\n", ""),
}


@pytest.mark.parametrize("where", LOADING)
def test_a_bst_hit_while_it_loads_is_told_once_it_hears(tmp_path, where):
    """Its own shim passes the stop on at once; a capture in the background starts `bst` itself with SIGINT ignored."""
    script, patch = LOADING[where]
    wrapper = script and "#!/bin/bash\n" + script
    with Cell(tmp_path, wrapper=wrapper, patch=patch, CELL_LATE_S="1", CELL_SECONDS="50") as cell:
        cell.start(preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_IGN))
        cell.built(".loading.core.bst")
        cell.kill(15)
        assert cell.wait() == 143 and cell.left() == {}
        assert cell.ended() == "stopped", cell.said()


def _counted(cell) -> None:
    """The fake `bst` keeps a mark for each SIGINT it hears. Two that come together are one to the kernel: `LATE`."""
    bst = cell.where / "bin" / "bst"
    told = "signal.signal(2, lambda *_: (stop.append(1), open(mark + '.told', 'a').write('x')))"
    text = bst.read_text().replace("signal.signal(2, lambda *_: stop.append(1))", told, 1)
    bst.write_text(text)
    assert told in text


@pytest.mark.parametrize(
    "script, patch",
    [
        ("../bin/bst build core.bst\n", ""),
        ("timeout 600 ../bin/bst build core.bst\n", ""),
        ("trap '' INT TERM\nbst build core.bst\n", ""),
        ("trap '' INT TERM HUP\nbst build core.bst\n", ""),
        ("trap '' INT TERM HUP\n../bin/bst build core.bst\n", ""),
        (None, KEEPER),
        ("timeout 600 ../bin/wrapped/bst build core.bst\n", ""),
        ("trap : INT\nset -m\n../bin/wrapped/bst build core.bst &\nwhile kill -0 $!; do wait; done\n", ""),
    ],
    ids=[
        "by its path",
        "under timeout",
        "deaf to two",
        "deaf to three",
        "deaf, by its path",
        "keeper",
        "its own script",
        "its own script, in a group of its own",
    ],
)
def test_one_ctrl_c_is_one_sigint_to_the_bst_whatever_its_script_ignores(tmp_path, script, patch):
    """UX-3082: a shim started with all three ignored recorded no `bst`, so the stop had nobody to tell."""
    wrapper = script and "#!/bin/bash\n" + script  # `dash` has no `set -m` off a terminal
    with Cell(tmp_path, wrapper=wrapper, patch=patch + LATE, CELL_SECONDS="50", CELL_STOP_S="4") as cell:
        _counted(cell)
        (cell.where / "bin" / "wrapped").mkdir()
        _script(cell.where / "bin" / "wrapped" / "bst", f'{cell.where}/bin/bst "$@"\n')
        cell.start()
        cell.built()
        cell.kill(2)
        assert cell.wait() == 130 and cell.left() == {}, cell.said()
        assert cell.ended() == "stopped" and pathlib.Path(f"{cell.mark}.told").read_text() == "x"


@pytest.mark.parametrize("script", ["sleep 4\nexec {}", "bash -c 'sleep 4; {}'"], ids=["exec", "the last of bash -c"])
def test_a_step_that_takes_the_place_of_its_deaf_shell_is_not_told(tmp_path, script):
    """The shell was there at the Ctrl-C, under the number its `bst` then has: a next step all the same."""
    wrapper = "#!/bin/bash\ntrap '' INT\n: > $CELL_MARK.step\n" + script.format("../bin/bst build core.bst")
    with Cell(tmp_path, wrapper=wrapper, CELL_SECONDS="3") as cell:
        cell.start()
        cell.built(".step")
        time.sleep(0.5)
        cell.kill(2)
        assert cell.wait() == 130 and cell.ended() == "completed", cell.said()


def test_what_reads_a_bst_in_its_group_is_not_told(tmp_path):
    """`bst | tee` under `set -m`: BuildStream hangs on a SIGINT once nobody reads its output."""
    reader = "import signal, sys; signal.signal(2, lambda *_: open(sys.argv[1], 'w').close()); sys.stdin.read()"
    script = f"trap : INT\nset -m\n../bin/bst build core.bst | python3 -c \"{reader}\" $CELL_MARK.reader &\n"
    with Cell(
        tmp_path, wrapper="#!/bin/bash\n" + script + "while kill -0 $!; do wait; done\n", CELL_SECONDS="50"
    ) as cell:
        cell.start()
        cell.built()
        time.sleep(0.5)
        cell.kill(2)
        assert cell.wait() == 130 and cell.ended() == "stopped", cell.said()
        assert not pathlib.Path(f"{cell.mark}.reader").exists()


@pytest.mark.parametrize("trap, step", [(": go on", "sleep 40"), ("", "sleep 4")], ids=["goes on", "ignores"])
@pytest.mark.parametrize("under", ["", "timeout 600 "])
def test_a_step_after_the_ctrl_c_is_not_told(tmp_path, trap, step, under):
    """A script that goes on after a SIGINT comes to a `bst` by its path: its own next step, as on main."""
    script = f"#!/bin/bash\ntrap '{trap}' INT\n: > $CELL_MARK.step\n{step}\n{under}../bin/bst build core.bst\n"
    with Cell(tmp_path, wrapper=script, CELL_SECONDS="3") as cell:
        cell.start()
        cell.built(".step")
        until(lambda: any(line.startswith("sleep ") for line in tagged(cell.tag).values()))
        cell.kill(2)
        assert cell.wait() == 130 and cell.ended() == "completed", cell.said()


def test_a_shell_that_ignored_the_signal_and_is_a_bst_by_the_next_look_is_told(monkeypatch):
    """It came between two looks from `sh` with SIGINT ignored to a `bst` that hears: `HEARD_S` later it is told, once."""
    now, sent, bst = [100.0], [], [False]
    proc = subprocess.Popen(["sleep", "50"], start_new_session=True)
    try:
        row = process_tree.Row(proc.pid, proc.pid, "S", 1, 7, "sh")
        monkeypatch.setattr(bst_run_wrapped.time, "monotonic", lambda: now[0])
        monkeypatch.setattr(bst_run_wrapped, "signal_build_group", lambda *_: None)
        monkeypatch.setattr(bst_run_wrapped.os, "getpgid", lambda _pid: proc.pid)
        monkeypatch.setattr(process_tree, "scan", lambda: {99999: row})
        monkeypatch.setattr(process_tree, "identity", lambda pid: (pid, 7))
        monkeypatch.setattr(process_tree, "alive", lambda _member: True)
        monkeypatch.setattr(process_tree, "runs", lambda _pid, name: bst[0] and name == "/bst")
        monkeypatch.setattr(process_tree, "disposes", lambda _pid, _sig, how: how == ("SigCgt" if bst[0] else "SigIgn"))
        monkeypatch.setattr(process_tree, "send", lambda member, sig: sent.append((member, sig)))
        stop = bst_run_wrapped._Stop(proc, print, capture_owner.Owner(), list)
        stop.signal(2)
        bst[0] = True
        for later in (0.3, 0.7, 1.4, 2.0):
            now[0] = 100.0 + later
            stop.tell()
            assert sent == ([((99999, 7), 2)] if later > 1.3 else []), later
    finally:
        proc.kill()
        proc.wait()


@pytest.mark.parametrize(
    "line, is_one",
    [
        ("python3 /a/bst b", 1),
        ("python3 -sP /a/bst b", 1),
        ("sh -c /a/bst", 0),
        ("vi x /a/bst", 0),
        ("gzip -k /a/bst", 0),
        ("make -C /a/bst", 0),
        ("/bin/bash /a/bst b", 1),
        ("/usr/bin/python3.13t /a/bst b", 1),
    ],
)
def test_a_bst_is_known_by_the_file_its_interpreter_runs(monkeypatch, line, is_one):
    """A distribution writes `#!/usr/bin/python3 -sP`."""
    monkeypatch.setattr(process_tree, "words", lambda _pid: line.encode().split())
    assert process_tree.runs(7, "/bst") == bool(is_one)


@pytest.mark.parametrize("ran", [["/v/python", "/v/bst", "build", "a.bst"], ["buildbox-casd", "--bind"]])
def test_only_the_keepers_own_command_is_its_bst(monkeypatch, ran):
    """What it adopted once that `bst` was dead gets the drain's signals, not a stop's."""
    proc = subprocess.Popen(["sleep", "50"], start_new_session=True)
    proc.kill_signal, proc.launched = signal.SIGUSR1, ["bst", "build", "a.bst"]
    try:
        row = process_tree.Row(proc.pid, 99999, "S", 1, 7, "x")
        monkeypatch.setattr(process_tree, "scan", lambda: {99999: row})
        monkeypatch.setattr(process_tree, "alive", lambda _member: True)
        monkeypatch.setattr(process_tree, "words", lambda _pid: [word.encode() for word in ran])
        monkeypatch.setattr(process_tree, "disposes", lambda _pid, _sig, how: how == "SigIgn")
        stop = bst_run_wrapped._Stop(proc, print, capture_owner.Owner(), None)
        stop.group = proc.pid
        stop.look()
        assert stop.told_late() == ([(99999, 7)] if "build" in ran else [])
    finally:
        proc.kill()
        proc.wait()


def test_a_stopped_shim_is_continued_by_a_stop(tmp_path):
    """UX-2961: it alone passes the signal on and reads what its `bst` still says."""
    with Cell(tmp_path, wrapper="#!/bin/sh\nbst build core.bst\n", CELL_SECONDS="50") as cell:
        _counted(cell)
        cell.start()
        cell.built()
        [shim] = _shims(cell)
        os.kill(shim, 19)
        until(lambda: process_tree.state(process_tree.identity(shim)) == "T")
        cell.kill(2)
        assert cell.wait() == 130 and cell.left() == {}
        assert cell.ended() == "stopped" and "Pipeline Summary" in cell.log.read_text()
        assert pathlib.Path(f"{cell.mark}.told").read_text() == "x"


def test_a_step_no_signal_reaches_holds_no_ctrl_c(tmp_path):
    """In a group of its own, with a handler, as `timeout 600 make` in a script is."""
    with Cell(tmp_path, wrapper="") as cell:
        _nested(cell, 1, True)
        (cell.where / "level0.sh").write_text("#!/bin/sh\ntimeout 600 " + _step(500))
        outer = cell.project / "wrapper.sh"
        outer.write_text(outer.read_text().rstrip("\n") + " &\nwait\n")
        cell.start()
        cell.built(".step")
        cell.kill(2)
        assert cell.wait() == 130 and cell.left() == {}, cell.said()


def test_a_deaf_script_behind_costs_another_build_nothing(tmp_path):
    with Cell(tmp_path, wrapper="", CELL_SECONDS="50", CELL_STOP_S="4") as cell:
        _nested(cell, 1, True)
        script, outer = cell.where / "level0.sh", cell.project / "wrapper.sh"
        script.write_text(f"#!/bin/sh\n{cell.where}/bin/bst build core.bst\n")
        line = outer.read_text().splitlines()[1]
        deaf = line.replace("level0.sh", "deaf.sh").replace("out0", "out1").replace("log0", "log1")
        (cell.where / "deaf.sh").write_text("#!/bin/sh\n" + _step(500))
        (cell.where / "deaf.sh").chmod(0o755)
        begun = "until [ -e $CELL_MARK.core.bst ]; do sleep 0.1; done"
        outer.write_text(f"#!/bin/sh\n{line} &\n{begun}\n{deaf} &\nwait\n")
        cell.start()
        cell.built(".step")
        cell.kill(2)
        assert cell.wait() == 130 and cell.left() == {}
        assert cell.ended() == "stopped", cell.said()


@pytest.mark.parametrize("beside", ["", "sleep 77 &\n"], ids=["alone", "a step left"])
def test_a_capture_behind_that_writes_its_report_is_waited_for(tmp_path, beside):
    late = "report = t._dump_report\nslow = 5 * any(word.endswith('out0.json') for word in sys.argv)\n"
    late += "t._dump_report = lambda *args: time.sleep(slow) or report(*args)\n"
    with Cell(tmp_path, wrapper="", patch=late, CELL_SECONDS="50") as cell:
        _nested(cell, 1, True)
        (cell.where / "level0.sh").write_text(f"#!/bin/sh\n{beside}bst build core.bst\n")
        outer = cell.project / "wrapper.sh"
        outer.write_text(outer.read_text().rstrip("\n") + " &\nwait\n")
        cell.start()
        cell.built()
        cell.kill(2)
        assert cell.wait() == 130 and cell.ended() == "stopped"
        assert (cell.where / "out0.json").exists(), cell.said()


def test_a_build_out_of_a_background_script_s_session_keeps_the_script(tmp_path):
    with Cell(tmp_path, wrapper="", CELL_SECONDS="50", CELL_STOP_S="4") as cell:
        _nested(cell, 1, True)
        script, outer = cell.where / "level0.sh", cell.project / "wrapper.sh"
        script.write_text("#!/bin/sh\nsetsid -w bst build core.bst 2>&1 | tee $CELL_MARK.tee\n")
        outer.write_text(outer.read_text().rstrip("\n") + " &\nwait\n")
        cell.start()
        cell.built()
        cell.kill(2)
        assert cell.wait() == 130 and cell.ended() == "stopped"
        assert "Pipeline Summary" in pathlib.Path(f"{cell.mark}.tee").read_text(), cell.said()


def test_a_capture_below_one_in_the_background_is_told_once(tmp_path):
    """It ignores SIGINT as the script it is a step of does, and has a build no shim records to stop."""
    with Cell(tmp_path, wrapper="", CELL_SECONDS="50", CELL_STOP_S="4") as cell:
        _nested(cell, 2, True)
        (cell.where / "level0.sh").write_text(f"#!/bin/sh\n{cell.where}/bin/bst build core.bst\n")
        outer = cell.project / "wrapper.sh"
        outer.write_text(outer.read_text().rstrip("\n") + " &\nwait\n")
        cell.start()
        cell.built()
        cell.kill(2)
        assert cell.wait() == 130 and cell.left() == {}
        assert cell.ended() == "stopped" and "interrupted again" not in cell.said(), cell.said()


@pytest.mark.parametrize("deaf", [False, True])
def test_what_an_inner_script_started_for_itself_is_left(tmp_path, deaf):
    with Cell(tmp_path, wrapper="") as cell:
        _nested(cell, 1, True, "timeout 600")
        step = "trap '' INT TERM\n" * deaf + "setsid sleep 61 &\n" + _step(45)
        (cell.where / "level0.sh").write_text("#!/bin/sh\n" + step)
        outer = cell.project / "wrapper.sh"
        outer.write_text(outer.read_text().rstrip("\n") + (" &\nwait\n" if not deaf else "\n"))
        cell.start()
        cell.built(".step")
        cell.kill(*[2] * (3 if deaf else 1), gap=1.2)
        assert cell.wait() == 130
        assert [command.split() for command in cell.left().values()] == [["sleep", "61"]], cell.said()


def test_a_record_cut_short_costs_no_other(tmp_path):
    path = tmp_path / "records"
    path.write_text("11 22\n33 4")
    bst_run_wrapped._record_pid(str(path), os.getpid())
    bst_run_wrapped._record_pid(str(path), os.getpid())
    assert bst_run_wrapped._recorded(str(path)) == [(11, 22), process_tree.identity(os.getpid())]


def test_a_second_ctrl_c_reaches_a_nested_bst_deaf_to_the_first(tmp_path):
    with Cell(tmp_path, wrapper="", mode="slow", CELL_SECONDS="50") as cell:
        _nested(cell, 1, True, "timeout 600")
        cell.start()
        cell.built()
        cell.kill(2, 2, gap=1.5)
        assert cell.wait() == 130
        assert cell.ended() == "stopped" and cell.left() == {}


def test_a_script_deaf_to_signals_in_a_capture_inside_a_capture_is_ended(tmp_path):
    """The outer capture kills the inner one, which alone knew that script's session."""
    with Cell(tmp_path, wrapper="") as cell:
        _nested(cell, 1, True)
        (cell.where / "level0.sh").write_text("#!/bin/sh\ntrap '' INT TERM\n: > $CELL_MARK.step\nsleep 40\n")
        cell.start()
        cell.built(".step")
        cell.kill(2, 2, 2, gap=1.2)
        assert cell.wait() == 130
        assert cell.left() == {} and "started for itself" not in cell.said()


@pytest.mark.parametrize("wrapped, sessions", [(False, 4), (True, 5)], ids=["direct", "wrapped"])
def test_each_session_of_an_inner_capture_is_known_to_the_outer_one(tmp_path, wrapped, sessions):
    with Cell(tmp_path, wrapper="", CELL_SECONDS="1") as cell:
        _nested(cell, 1, wrapped)
        text = (cell.project / "wrapper.sh").read_text()
        (cell.project / "wrapper.sh").write_text(text.replace(" run ", " run --inhibit "))
        for name in ("systemd-inhibit", "gnome-session-inhibit"):
            _script(cell.where / "bin" / name, 'while [ "$1" != sh ]; do shift; done\nexec "$@"\n')
        cell.start()
        cell.built()
        found = cell.project.glob(".bga/tmp/*/bst-shim/" + bst_run_wrapped.SESSIONS_NAME)
        records = max(found, key=lambda path: path.stat().st_size)  # the inner one has its shim's locks too
        for leader, capture in bst_run_wrapped._recorded_sessions(records):
            assert process_tree.alive(leader) and process_tree.alive(capture) and os.getsid(leader[0]) == leader[0]
            sessions -= 1
        assert sessions == 0 and cell.wait() == 0, cell.said()


def test_one_ctrl_c_reaches_the_bst_of_an_inner_capture_without_a_log_once(tmp_path):
    """Not the script's first build, so no shim records it."""
    with Cell(tmp_path, wrapper="", patch=LATE, CELL_STOP_S="4", CELL_SECONDS_first="0.1") as cell:
        _nested(cell, 1, False)
        text = (cell.project / "wrapper.sh").read_text().replace(f"--wrapped-log {cell.where}/log0", "")
        (cell.project / "wrapper.sh").write_text(text.replace("#!/bin/sh\n", "#!/bin/sh\nbst build first.bst\n"))
        bst = cell.where / "bin" / "bst"
        told = "signal.signal(2, lambda *_: (stop.append(1), open(mark + '.told', 'a').write('x')))"
        bst.write_text(bst.read_text().replace("signal.signal(2, lambda *_: stop.append(1))", told, 1))
        cell.start()
        cell.built(".core.bst")
        cell.kill(2)
        assert cell.wait() == 130
        assert cell.ended() == "stopped" and cell.left() == {}
        assert pathlib.Path(f"{cell.mark}.told").read_text() == "x"


def _shims(cell) -> list:
    """Each running shim of `cell`'s captures, the outermost capture's first."""
    found = [(command, pid) for pid, command in tagged(cell.tag).items() if "/bst-shim/bst" in command]
    return [pid for _command, pid in sorted(found, key=lambda row: row[1], reverse=True)]


GONE = "was gone before the build it recorded had ended"


@pytest.mark.parametrize("bst_too", [False, True], ids=["bst runs on", "bst killed too"])
@pytest.mark.parametrize("then, code", [("exit 0", 1), ("sleep 1\nexit 0", 1), ("exit 3", 3)])
def test_a_build_whose_shim_was_killed_is_stopped_with_the_wrapper(tmp_path, then, code, bst_too):
    """UX-2683: the capture ended 0 beside a build still running; `buildbox-casd` outlives its `bst` in a group of its own."""
    with Cell(tmp_path, wrapper=f"#!/bin/sh\nbst build core.bst\n{then}\n", CELL_SECONDS="50") as cell:
        cell.start()
        cell.built()
        bst = int(until(pathlib.Path(f"{cell.mark}.core.bst").read_text))
        for pid in [*_shims(cell), *[bst] * bst_too]:
            os.kill(pid, 9)
        assert cell.wait() == code and cell.left() == {}, cell.said()
        assert GONE in cell.said() and cell.ended() == ""
        assert "Return code:" not in cell.log.read_text()


def test_what_a_dead_shims_bst_started_with_no_environment_goes_too(tmp_path):
    """A set-uid `bwrap`'s cannot be read, so the mark is looked for above a process as well."""
    with Cell(tmp_path, wrapper="#!/bin/sh\nbst build core.bst\n", CELL_SECONDS="50") as cell:
        bst = cell.where / "bin" / "bst"
        bare = "bare = subprocess.Popen(['sh', '-c', 'trap \"\" TERM; sleep 45; :'], env={})\nopen(mark + '.bare', 'w').write(str(bare.pid))\n"
        bst.write_text(bst.read_text().replace("server = casd()\n", "server = casd()\n" + bare, 1))
        cell.start()
        cell.built()
        os.kill(*_shims(cell), 9)
        assert cell.wait() == 137
        assert process_tree.identity(int(pathlib.Path(f"{cell.mark}.bare").read_text())) is None


@pytest.mark.parametrize(
    "script",
    [
        "timeout -s KILL 2 bst build core.bst || true",
        "bst build core.bst & until [ -e $CELL_MARK ]; do sleep 0.1; done; kill -9 $!; exit 0",
    ],
    ids=["timeout", "in the background"],
)
def test_a_shim_killed_as_the_script_ends_is_seen(tmp_path, script):
    """`timeout` kills itself with its command: the shim is still dying when the script is over."""
    with Cell(tmp_path, wrapper=f"#!/bin/sh\n{script}\n", CELL_SECONDS="50") as cell:
        cell.start()
        assert cell.wait() == 1 and cell.left() == {}, cell.said()
        assert GONE in cell.said()


def _recorder(tmp_path):
    (tmp_path / "log").touch()
    return bst_run_wrapped._Recorder(str(tmp_path), str(tmp_path / "log"))


@pytest.mark.parametrize("held", [True, False], ids=["one that lives", "one that is gone"])
def test_who_records_is_asked_of_a_lock_not_of_a_pid(tmp_path, held):
    """A shim in a pid namespace of its own is another process under its number here."""
    seen = _recorder(tmp_path)
    fd = bst_run_wrapped._holds(str(tmp_path))
    if not held:
        os.close(fd)
    assert seen.gone() is not held and seen.left(capture_owner.current()) is not held
    os.pwrite(seen.fd, bst_run_wrapped.OVER, 0)
    assert not seen.gone() and not seen.left(capture_owner.current()), "its build is over"
    seen.close()


def test_the_look_waits_for_a_shim_that_opened_the_log_and_for_no_other(tmp_path):
    seen = _recorder(tmp_path)
    late = threading.Timer(0.3, lambda: os.close(bst_run_wrapped._holds(str(tmp_path))))
    late.start()
    assert seen.left(capture_owner.current()), "it had the log, then the lock, and died"
    late.join()
    os.pwrite(seen.fd, bst_run_wrapped.NOBODY, 0)
    (tmp_path / "log").unlink()
    began = time.monotonic()
    assert not seen.left(capture_owner.current()) and time.monotonic() - began < 0.5, "no `bst build` ran"
    seen.close()


def test_a_build_that_ends_as_its_lock_is_read_is_over(tmp_path, monkeypatch):
    seen = _recorder(tmp_path)
    os.close(bst_run_wrapped._holds(str(tmp_path)))
    taken = bst_run_wrapped.fcntl.flock

    def last_word(fd, how):
        os.pwrite(seen.fd, bst_run_wrapped.OVER, 0)
        return taken(fd, how)

    monkeypatch.setattr(bst_run_wrapped.fcntl, "flock", last_word)
    assert not seen.gone()
    seen.close()


def test_only_a_running_process_answers(tmp_path):
    """One that is stopped, dead, gone or another under its number is not waited for; a mark is a whole entry."""
    child = subprocess.Popen(["sleep", "60"], env={**os.environ, "BGA_CELL": "/a/bc"})
    try:
        member = until(lambda: process_tree.identity(child.pid))
        assert process_tree.answers(member) and not process_tree.answers((child.pid, member[1] + 1))
        until(lambda: process_tree.has(child.pid, "BGA_CELL=/a/bc"))
        assert not process_tree.has(child.pid, "BGA_CELL=/a/b")
        os.kill(child.pid, 19)
        until(lambda: not process_tree.answers(member))
        os.kill(child.pid, 18)
        until(lambda: process_tree.answers(member))
        child.kill()
        until(lambda: not process_tree.answers(member))
    finally:
        child.kill()
        child.wait()
    assert not process_tree.answers(member)


def test_a_traced_process_answers(monkeypatch):
    """`strace -f bga capture run ...` stops it at each call, for a moment."""
    monkeypatch.setattr(process_tree, "_row", lambda _path: process_tree.Row(1, 1, "t", 1, 5, "python"))
    assert process_tree.answers((9, 5))


def test_a_dead_shims_build_is_ended_once_with_stderr_refused(tmp_path, monkeypatch):
    """And a process that took the number of one already ended is not of that build."""
    seen, asked = _recorder(tmp_path), []
    os.close(bst_run_wrapped._holds(str(tmp_path)))

    def refused(_line):
        raise OSError(errno.EPIPE, "refused")

    def end(build, _reap):
        def row(parent, start):
            return process_tree.Row(parent, 1, "S", 1, start, "bst")

        asked.append(build({7: row(1, 100), 8: row(7, 101), 9: row(1, 5)}))
        asked.append(build({7: row(1, 999), 8: row(1, 101), 9: row(1, 5)}))

    monkeypatch.setattr(bst_run_wrapped, "_to_stderr", refused)
    monkeypatch.setattr(process_tree, "end", end)
    monkeypatch.setattr(process_tree, "has", lambda pid, _mark: pid == 7 and not asked)
    assert seen.gone()
    assert seen.settled(capture_owner.current(), 0) == 1
    assert [set(found) for found in asked] == [{(7, 100), (8, 101)}, {(8, 101)}] and not seen.gone()
    seen.close()


@pytest.mark.parametrize("call", ["open", "flock"])
def test_a_shim_whose_lock_is_refused_is_not_taken_for_a_dead_one(tmp_path, monkeypatch, call):
    """NFS may refuse one; a build is ended only over a lock that was held."""
    seen = _recorder(tmp_path)

    def refused(*_args):
        raise OSError(errno.EBADF, "refused")

    monkeypatch.setattr(bst_run_wrapped.os if call == "open" else bst_run_wrapped.fcntl, call, refused)
    assert bst_run_wrapped._holds(str(tmp_path)) is None
    monkeypatch.undo()
    assert not seen.gone() and not seen.left(capture_owner.current())
    seen.close()


def test_a_script_that_shuts_the_scratch_ends_no_healthy_build(tmp_path):
    """What the shim says goes through a file it has open, not through a directory's entries."""
    script = "bst build core.bst &\nuntil [ -e $CELL_MARK ]; do sleep 0.1; done\nmv .bga/tmp/*/bst-shim/recorder ../moved\nwait\n"
    with Cell(tmp_path, wrapper="#!/bin/sh\n" + script, CELL_SECONDS="1") as cell:
        cell.start()
        assert cell.wait() == 0 and GONE not in cell.said()
        assert (cell.where / "moved").exists() and cell.ended() == "completed"


WAITS = "the script has ended and its `bst build` still runs"


@pytest.mark.parametrize("then, code", [("exit 0", 0), ("exit 3", 3)])
def test_a_build_the_script_leaves_is_waited_for(tmp_path, then, code):
    """UX-2960: the capture ended with the script, and the build went on into no report."""
    script = f"bst build core.bst &\nuntil [ -e $CELL_MARK ]; do sleep 0.1; done\n{then}\n"
    with Cell(tmp_path, wrapper="#!/bin/sh\n" + script, CELL_SECONDS="3") as cell:
        cell.start()
        assert cell.wait() == code and cell.left() == {}
        assert cell.ended() == "completed" and cell.said().count(WAITS) == 1
        assert "Return code: 0" in cell.log.read_text()


@pytest.mark.parametrize("what, code", [("ctrl-c", 130), ("the shim killed", 1)])
def test_the_wait_for_a_left_build_ends(tmp_path, what, code):
    script = "bst build core.bst &\nuntil [ -e $CELL_MARK ]; do sleep 0.1; done\n"
    with Cell(tmp_path, wrapper="#!/bin/sh\n" + script, CELL_SECONDS="50") as cell:
        cell.start()
        until(lambda: WAITS in cell.said())
        if what == "ctrl-c":
            cell.kill(2)
        else:
            os.kill(*_shims(cell), 9)
        assert cell.wait() == code and cell.left() == {}, cell.said()
        assert cell.ended() == ("stopped" if what == "ctrl-c" else "") and (GONE in cell.said()) == (code == 1)


@pytest.mark.parametrize("job", [False, True], ids=["alone", "a job keeps its output"])
@pytest.mark.parametrize("ends, status", [("sys.exit(77)", 77), ("os.kill(os.getpid(), 9)", -9)])
def test_the_status_of_a_left_build_is_named(tmp_path, job, ends, status):
    """The capture's exit is the script's, as after `bst build || true`, so nothing else says that the build failed."""
    script = "bst build core.bst &\nuntil [ -e $CELL_MARK ]; do sleep 0.1; done\n"
    with Cell(tmp_path, wrapper="#!/bin/sh\n" + script, CELL_SECONDS="3") as cell:
        bst = cell.where / "bin" / "bst"
        job = (
            "server = casd()\nsubprocess.Popen(['sleep', '300'], start_new_session=True)\n"
            if job
            else "server = casd()\n"
        )
        bst.write_text(bst.read_text().replace("sys.exit(1 if stop else 0)", ends).replace("server = casd()\n", job, 1))
        cell.start()
        assert cell.wait() == 0
        assert (
            cell.said().count(f"the `bst build` that the script left running has ended with exit status {status}.") == 1
        ), cell.said()


def test_a_build_whose_shim_is_about_to_take_its_lock_is_named_too(tmp_path, monkeypatch, capsys):
    """The script ended in between: what it left is known only once the capture looks again."""
    seen = _recorder(tmp_path)
    monkeypatch.setattr(bst_run_wrapped, "DYING_S", 0.0)
    says = iter([bst_run_wrapped.NOBODY] + [bst_run_wrapped.HOLDS] * 3)
    monkeypatch.setattr(seen, "says", lambda: next(says, bst_run_wrapped.OVER))
    monkeypatch.setattr(seen, "gone", lambda: False)
    assert seen.settled(capture_owner.current(), 0) == 0
    said = capsys.readouterr().err
    assert WAITS in said and "has ended with exit status" in said
    seen.close()


#: A shim that is refused its lock, as on some NFS.
LOCKLESS = """
from tools import bst_run_wrapped
write_shim = bst_run_wrapped.write_bst_shim
def lockless(*told):
    path = write_shim(*told)
    with open(path) as handle:
        text = handle.read().replace("sys.exit(shim_main(", "import tools.bst_run_wrapped as w\\nw._holds = lambda _dir: None\\nsys.exit(shim_main(")
    with open(path, "w") as handle:
        handle.write(text)
    return path
bst_run_wrapped.write_bst_shim = lockless
"""


@pytest.mark.parametrize("left", [True, False], ids=["left", "waited for by its script"])
def test_a_left_build_that_cannot_be_waited_for_is_named(tmp_path, left):
    script = "bst build core.bst &\nuntil [ -e $CELL_MARK ]; do sleep 0.1; done\n"
    script += "" if left else "wait\nbst shell core.bst &\nsleep 0.5\n"
    with Cell(tmp_path, wrapper="#!/bin/sh\n" + script, patch=LOCKLESS, CELL_SECONDS="8" if left else "1") as cell:
        bst = cell.where / "bin" / "bst"
        bst.write_text(
            bst.read_text().replace(
                "if verb is None:\n", "if verb is None:\n    'shell' in sys.argv and time.sleep(9)\n"
            )
        )
        cell.start()
        assert cell.wait() == 0 and (cell.ended() == "") is left
        assert ("a lock was refused and bga cannot wait for it" in cell.said()) is left, cell.said()
        assert WAITS + ": waiting" not in cell.said()


def test_a_left_builds_closing_lines_are_waited_for(tmp_path):
    """Its `bst` has ended, and a job keeps the output for a moment: the log still gets its last line."""
    script = "bst build core.bst &\nuntil [ -e $CELL_MARK ]; do sleep 0.1; done\n"
    with Cell(tmp_path, wrapper="#!/bin/sh\n" + script, CELL_SECONDS="2") as cell:
        bst = cell.where / "bin" / "bst"
        job = "server = casd()\nsubprocess.Popen(['sleep', '2.5'], start_new_session=True)\n"
        bst.write_text(bst.read_text().replace("server = casd()\n", job, 1))
        cell.start()
        assert cell.wait() == 0 and cell.ended() == "completed" and WAITS in cell.said()
        assert "Return code: 0" in cell.log.read_text()


@pytest.mark.parametrize("job", ["sleep 300", "while sleep 0.05; do echo x; done"], ids=["silent", "never silent"])
def test_a_job_that_keeps_a_left_builds_output_is_not_waited_for(tmp_path, job):
    """The build is over once its `bst` has ended."""
    script = "bst build core.bst &\nuntil [ -e $CELL_MARK ]; do sleep 0.1; done\n"
    with Cell(tmp_path, wrapper="#!/bin/sh\n" + script, CELL_SECONDS="2") as cell:
        bst = cell.where / "bin" / "bst"
        held = f"server = casd()\nsubprocess.Popen({['sh', '-c', job]}, start_new_session=True)\n"
        bst.write_text(bst.read_text().replace("server = casd()\n", held, 1))
        cell.start()
        assert cell.wait() == 0 and cell.ended() == "completed" and WAITS in cell.said()


def test_a_shim_killed_once_its_bst_had_ended_costs_no_exit(tmp_path):
    """UX-2962: a job of that `bst` still holds its output, so the shim reads on; the job is ended all the same."""
    with Cell(tmp_path, wrapper="#!/bin/sh\nbst build core.bst\nexit 0\n", CELL_SECONDS="0.3") as cell:
        bst = cell.where / "bin" / "bst"
        job = "server = casd()\nsubprocess.Popen(['sleep', '77'], start_new_session=True)\n"
        bst.write_text(bst.read_text().replace("server = casd()\n", job, 1))
        cell.start()
        until(lambda: cell.ended())
        shim_dir = next(cell.project.glob(".bga/tmp/*/bst-shim"))
        until(lambda: (shim_dir / bst_run_wrapped.RECORDER_NAME).read_bytes() == b"e0    ")
        os.kill(*_shims(cell), 9)
        assert cell.wait() == 0 and cell.left() == {}, cell.said()
        assert GONE not in cell.said() and "sleep (" in cell.said()


def test_a_ctrl_c_as_the_script_leaves_its_build_gives_that_the_grace(tmp_path):
    """It comes in the second a shim that holds the lock is looked at."""
    script = "bst build core.bst &\nuntil [ -e $CELL_MARK ]; do sleep 0.1; done\n: > $CELL_MARK.w\n"
    with Cell(tmp_path, wrapper="#!/bin/sh\n" + script, CELL_SECONDS="50", CELL_STOP_S="4") as cell:
        cell.start()
        cell.built(".w")
        time.sleep(0.4)
        cell.kill(2)
        assert cell.wait() == 130 and cell.left() == {}
        assert cell.ended() == "stopped", cell.said()


def test_a_build_the_script_leaves_as_its_log_opens_is_a_live_one(tmp_path):
    script = "bst build core.bst &\nwhile ! [ -e ../log ]; do :; done\nexit 0\n"
    with Cell(tmp_path, wrapper="#!/bin/sh\n" + script, CELL_SECONDS="2") as cell:
        cell.start()
        assert cell.wait() == 0 and GONE not in cell.said()
        until(cell.ended)


def test_a_shim_killed_while_its_bst_stops_costs_no_grace(tmp_path):
    with Cell(tmp_path, mode="slow", wrapper="#!/bin/sh\nbst build core.bst\nsleep 50\n", CELL_SECONDS="50") as cell:
        cell.start()
        cell.built()
        shim = _shims(cell)
        cell.kill(2)
        time.sleep(1)
        os.kill(*shim, 9)
        assert cell.proc.wait(30) == 130 and cell.left() == {}, cell.said()
        assert GONE in cell.said()


def test_a_bst_whose_shim_is_killed_during_its_stop_keeps_its_grace(tmp_path):
    """`timeout -k 1` kills the shim a second after the Ctrl-C it passed on: `bst` is told once more, and waited for."""
    script = "#!/bin/sh\nexec timeout -k 1 600 bst build core.bst\n"
    with Cell(tmp_path, mode="slow", wrapper=script, CELL_SECONDS="50", CELL_STOP_S="4") as cell:
        cell.start()
        cell.built()
        cell.kill(2)
        assert cell.proc.wait(30) == 130 and cell.left() == {}, cell.said()
        assert cell.ended() == "stopped" and cell.said().count(GONE) == 1, cell.said()


@pytest.mark.parametrize("bst_too", [False, True], ids=["shim", "shim and bst"])
def test_what_a_dead_shims_bst_leaves_goes_after_the_stop(tmp_path, bst_too):
    """A sandbox in a session of its own, which the stop's signals do not reach."""
    with Cell(tmp_path, wrapper="#!/bin/sh\nbst build core.bst\n", CELL_SECONDS="50", CELL_STOP_S="2") as cell:
        bst = cell.where / "bin" / "bst"
        job = "server = casd()\nsubprocess.Popen(['sleep', '77'], stdout=subprocess.DEVNULL, start_new_session=True)\n"
        bst.write_text(bst.read_text().replace("server = casd()\n", job, 1))
        cell.start()
        cell.built()
        bst = int(until(pathlib.Path(f"{cell.mark}.core.bst").read_text))
        shims = _shims(cell)
        cell.kill(2)
        time.sleep(0.5)
        for pid in [*shims, *[bst] * bst_too]:
            os.kill(pid, 9)
        assert cell.proc.wait(30) == 130 and cell.left() == {}, cell.said()


def test_a_shim_killed_in_a_stop_costs_another_build_nothing(tmp_path):
    script = "bst build core.bst &\nuntil [ -e $CELL_MARK.core.bst ]; do sleep 0.1; done\nbst build two.bst\n"
    with Cell(tmp_path, wrapper="#!/bin/sh\n" + script, CELL_SECONDS="50", CELL_STOP_S="3") as cell:
        cell.start()
        cell.built(".two.bst")
        shims = _shims(cell)
        cell.kill(2)
        time.sleep(1)
        os.kill(*shims, 9)
        assert cell.proc.wait(30) == 130 and cell.left() == {}, cell.said()
        assert cell.ended("two.bst") == "stopped", cell.said()


def test_an_inner_shim_killed_in_a_stop_is_no_second_ctrl_c_for_the_outer_one(tmp_path):
    """The `bst` the inner shim ran is the outer capture's shim, which would count the SIGTERM."""
    with Cell(tmp_path, wrapper="", CELL_SECONDS="50", CELL_STOP_S="5") as cell:
        _nested(cell, 1, True)
        cell.start()
        cell.built()
        shims = _shims(cell)
        above = {pid: int(pathlib.Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[1]) for pid in shims}
        cell.kill(2)
        time.sleep(1.5)
        os.kill(*[pid for pid in shims if above[pid] not in shims], 9)
        assert cell.proc.wait(30) == 130 and cell.left() == {}, cell.said()
        assert cell.ended() == "stopped", cell.said()


def test_only_a_sigterm_as_a_grace_runs_out_is_the_outer_captures():
    owner = capture_owner.Owner(False)
    owner.lapsed_at = time.monotonic()
    owner._on(15, None)
    assert owner.presses == 0
    owner._on(1, None)
    assert owner.presses == 1, "a hangup is the user's"
    owner.counted_at = None
    owner._on(2, None)
    assert owner.presses == 2, "so is a Ctrl-C"


def test_a_shim_interrupted_before_its_build_says_it_is_over(tmp_path, monkeypatch):
    def interrupted(*_args, **_more):
        raise KeyboardInterrupt

    seen = _recorder(tmp_path)
    monkeypatch.setattr(bst_run_wrapped, "run_wrapped", interrupted)
    with pytest.raises(KeyboardInterrupt):
        bst_run_wrapped._record_build(["build"], str(tmp_path), os.open(tmp_path / "log", os.O_WRONLY), False)
    assert seen.says() == bst_run_wrapped.OVER
    seen.close()


def test_a_stopped_inner_capture_is_not_waited_for(tmp_path):
    """It hears nothing, so its `bst` is told by the outer one. In the script's group: the kernel wakes one of its own."""
    with Cell(tmp_path, wrapper="", CELL_SECONDS="50") as cell:
        _nested(cell, 1, True)
        outer = cell.project / "wrapper.sh"
        outer.write_text(outer.read_text().rstrip("\n") + " &\nwait\n")
        cell.start()
        cell.built()
        inner = [pid for pid, command in tagged(cell.tag).items() if "/log0 " in command]
        os.kill(*inner, 19)
        cell.kill(2)
        assert cell.proc.wait(30) == 130 and cell.left() == {}, cell.said()
        assert cell.ended() == "stopped"


def test_a_ctrl_c_after_the_shim_was_killed_waits_for_nothing(tmp_path):
    """`bst` 2.8.2 hangs on a SIGINT once nobody reads its output, for the whole grace."""
    with Cell(tmp_path, mode="slow", wrapper="#!/bin/sh\nbst build core.bst\nsleep 50\n", CELL_SECONDS="50") as cell:
        cell.start()
        cell.built()
        os.kill(*_shims(cell), 9)
        time.sleep(0.5)
        cell.kill(2)
        assert cell.proc.wait(30) == 130 and cell.left() == {}, cell.said()


def test_a_build_the_script_left_running_is_not_taken_for_a_dead_shims(tmp_path):
    script = "bst build core.bst &\nuntil [ -e $CELL_MARK ]; do sleep 0.1; done\n"
    with Cell(tmp_path, wrapper="#!/bin/sh\n" + script, CELL_SECONDS="4") as cell:
        cell.start()
        cell.built()
        assert cell.wait() == 0 and GONE not in cell.said()
        until(cell.ended)
        assert cell.ended() == "completed"


@pytest.mark.parametrize("which", [0, 1], ids=["the inner shim", "the outer shim"])
def test_a_shim_killed_in_a_capture_inside_a_capture_leaves_nothing(tmp_path, which):
    with Cell(tmp_path, wrapper="", CELL_SECONDS="50") as cell:
        _nested(cell, 1, True)
        cell.start()
        cell.built()
        os.kill(sorted(_shims(cell))[which], 9)
        assert cell.wait() != 0 and cell.left() == {}, cell.said()
        assert GONE in cell.said()


@pytest.mark.parametrize("under", ["timeout 600", ""], ids=["timeout", "ignores SIGINT"])
@pytest.mark.parametrize(
    "mode, presses, by_path",
    [("graceful", 1, True), ("graceful", 1, False), ("slow", 2, False)],  # by its path, a second one ends its script
    ids=["bst by its path", "bst through PATH", "a second Ctrl-C"],
)
def test_a_capture_nobody_waits_for_has_the_grace_of_a_build(tmp_path, under, by_path, mode, presses):
    """UX-2801: one Ctrl-C ends the script, and the sweep gave its background capture 2 s."""
    with Cell(tmp_path, mode=mode, wrapper="", CELL_SECONDS="50", CELL_STOP_S="4") as cell:
        log = _nested(cell, 1, True, under)
        bst = f"{cell.where}/bin/bst" if by_path else "bst"
        (cell.where / "level0.sh").write_text(f"#!/bin/sh\n{bst} build core.bst\n")
        outer = cell.project / "wrapper.sh"
        outer.write_text(outer.read_text().rstrip("\n") + " &\nwait\n")
        fake, one = cell.where / "bin" / "bst", "signal.signal(2, lambda *_: stop.append(1))\nif"
        assert one in fake.read_text()
        told = "signal.signal(2, lambda *_: (stop.append(1), open(mark + '.told', 'a').write('x')))\nif"
        fake.write_text(fake.read_text().replace(one, told, 1))
        cell.start()
        cell.built()
        cell.kill(*[2] * presses, gap=1.5)
        assert cell.wait() == 130 and cell.left() == {}, cell.said()
        assert cell.ended() == "stopped" and "ended what the capture had left" not in cell.said()
        assert by_path or presses > 1 or "Pipeline Summary" in log.read_text()
        assert mode == "slow" or pathlib.Path(f"{cell.mark}.told").read_text() == "x", "one Ctrl-C, one SIGINT"


@pytest.mark.parametrize("by_path", [True, False], ids=["bst by its path", "bst through PATH"])
@pytest.mark.parametrize("under", ["timeout 600", ""], ids=["timeout", "ignores SIGINT"])
def test_a_second_ctrl_c_is_one_sigterm_to_the_bst_of_a_capture_behind(tmp_path, by_path, under):
    with Cell(tmp_path, mode="slow", wrapper="", CELL_SECONDS="50", CELL_STOP_S="4") as cell:
        _nested(cell, 1, False, under)
        outer, bst = cell.project / "wrapper.sh", cell.where / "bin" / "bst"
        path = f"-- {bst} build" if by_path else "-- bst build"
        outer.write_text(outer.read_text().replace("-- bst build", path).rstrip("\n") + " &\nwait\n")
        told = "signal.signal(15, lambda *_: (stop.append(1), open(mark + '.told', 'a').write('x')))"
        text = bst.read_text().replace("signal.signal(15, lambda *_: stop.append(1))", told, 1)
        bst.write_text(text)
        assert told in text
        cell.start()
        cell.built()
        cell.kill(2, 2, gap=1.5)
        assert cell.wait() == 130 and cell.left() == {}, cell.said()
        assert cell.ended() == "stopped" and pathlib.Path(f"{cell.mark}.told").read_text() == "x"


@pytest.mark.parametrize("nested", [None, "timeout 600", ""], ids=["one capture", "two", "two, SIGINT ignored"])
def test_a_grace_that_runs_out_in_two_stops_is_no_second_ctrl_c(tmp_path, nested):
    """A capture's SIGTERM came as its shim, or an inner capture, began a SIGTERM step of its own, and ended that."""
    script = "" if nested is not None else "#!/bin/sh\nbst build core.bst\n"
    env = {"CELL_SECONDS": "50", "CELL_STOP_S": "3", "BGA_INTERRUPT_GRACE_SECONDS": "2"}
    with Cell(tmp_path, mode="slow", wrapper=script, **env) as cell:
        if nested is not None:
            _nested(cell, 1, True, nested)
            outer = cell.project / "wrapper.sh"
            outer.write_text(outer.read_text().rstrip("\n") + " &\nwait\n")
        cell.start()
        cell.built()
        cell.kill(2)
        assert cell.wait() == 130 and cell.left() == {}
        assert cell.ended() == "stopped", cell.said()
