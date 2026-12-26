"""UX-2803, UX-2800, UX-2802: a capture that started no `bst` changes no file an earlier one left, and one that did leaves
at each named path its own record or none, and reads no other."""

import json
import os
import pathlib
import shutil
import signal
import subprocess
import time

import pytest

from tests.capture_cells import FULL_LOG, WRAPPERS, Cell, until
from tools import bst_native_build_tracer as tracer

INT = signal.SIGINT
OLD_ROW = json.dumps({"invocation_id": "s1", "element": "old.bst", "spine_traced": True}) + "\n"
NEW_ROW = OLD_ROW.replace("old.bst", "new.bst")
NAMED = {
    "--invocation-log": "inv",
    "--argv-log": "argv",
    "--raw-log": "raw",
    "--cpu-samples": "cpu",
    "--host-samples": "host",
}
#: An inhibitor that never answers: the wait before the build starts.
HANGS = '#!/bin/sh\ntrap "" TERM\n: > "$CELL_MARK.asked"\nexec sleep 100\n'
LONG_WAIT = "from tools import bst_run_wrapped\nbst_run_wrapped.LOCK_WAIT_S = 1000.0\n"
POOL_IS_FULL = """
def full(self): raise OSError(errno.ENOSPC, "No space left on device")
lifecycle.Pool.__enter__ = full
"""
READ_ONLY = 'mount --bind "$1" "$1" && mount -o remount,ro,bind "$1" && shift && exec "$@"'
ROW_THEN_BUILD = f"#!/bin/sh\necho '{NEW_ROW.strip()}' >> \"$BST_TRACE_INVOCATION_LOG\"\nbst build core.bst\n"
#: What the hook and the `bwrap` shim leave of one sandbox, under a `bst` the script starts by its path.
A_SANDBOX_RAN = (
    'echo "START pid=2 ppid=1 ts=1.0 element=core.bst cmd=/usr/bin/cc" > "$BST_TRACE_BIND_SRC/trace.log"; '
    f"echo '{NEW_ROW.strip()}' >> \"$BST_TRACE_INVOCATION_LOG\""
)
BSTS_FIRST_LINE_REFUSED = FULL_LOG.replace("self.lines > 4", "self.lines > 2")
FIRST_LINE_REFUSED = FULL_LOG.replace("self.lines > 4", "self.lines > 0")


def _may_mount() -> bool:
    argv = ["unshare", "-Urm", "sh", "-c", "mount -t tmpfs none /mnt"]
    return bool(shutil.which("unshare")) and subprocess.run(argv, capture_output=True).returncode == 0


needs_mount = pytest.mark.skipif(
    not _may_mount(), reason="this host refuses an unprivileged user namespace (unshare -Urm)"
)


def _cell(tmp_path, seeded=True, inhibit=False, **kw) -> tuple:
    """A capture whose every named output is there already, with an earlier build's rows; `(cell, {path: its text})`."""
    old = tmp_path / "old"
    old.mkdir()
    extra = [word for flag, name in NAMED.items() for word in (flag, str(old / name))]
    cell = Cell(tmp_path, extra=(*extra, *(["--inhibit"] if inhibit else [])), **{"CELL_SECONDS": "0.1", **kw})
    if inhibit:
        for name in ("gnome-session-inhibit", "systemd-inhibit"):
            (cell.where / "bin" / name).write_text(HANGS)
            (cell.where / "bin" / name).chmod(0o755)
    paths = [*(old / name for name in NAMED.values()), old / "inv.recc.jsonl", cell.log, cell.out]
    paths[len(NAMED)] = pathlib.Path(tracer.recc_cost.sidecar_path(str(old / "inv")))
    paths += [
        pathlib.Path(f"{cell.out}.jobserver_{name}") for name in ("ledger.jsonl", "status.json", "broker_status.json")
    ]
    for path in paths if seeded else ():
        path.write_text(OLD_ROW * 3)
    return cell, {path: path.read_text() for path in paths if seeded}


def _untouched(earlier: dict) -> None:
    assert {path.name: path.read_text() if path.exists() else None for path in earlier} == {
        path.name: text for path, text in earlier.items()
    }


@pytest.mark.parametrize("wrapper", [None, WRAPPERS["wrapper"]], ids=["direct", "script"])
def test_a_build_with_no_sandbox_reads_no_earlier_row(tmp_path, wrapper):
    cell, earlier = _cell(tmp_path, wrapper=wrapper)
    with cell:
        cell.start()
        assert cell.wait() == 0, cell.said()
        report = json.loads(cell.out.read_text())
        assert report.get("spine_policy") is None and "old.bst" not in json.dumps(report)
        assert not report.get("lost_records")
        assert not (tmp_path / "old" / "inv").exists() and not (tmp_path / "old" / "argv").exists()
        ours = [path for path in earlier if wrapper is None or "jobserver" not in path.name]
        assert not [path for path in ours if path.exists() and "old.bst" in path.read_text()]


def test_its_own_rows_replace_them(tmp_path):
    cell, _earlier = _cell(tmp_path, wrapper=ROW_THEN_BUILD)
    with cell:
        cell.start()
        assert cell.wait() == 0, cell.said()
        assert (tmp_path / "old" / "inv").read_text() == NEW_ROW
        assert json.loads(cell.out.read_text())["spine_policy"]["sandboxes"] == 1


@needs_mount
@pytest.mark.parametrize("wrapper", [None, ROW_THEN_BUILD], ids=["no row", "a row"])
def test_an_earlier_log_that_will_not_go_is_named_and_not_read(tmp_path, wrapper):
    cell, _earlier = _cell(tmp_path, wrapper=wrapper)
    for flag in ("--raw-log", "--cpu-samples", "--host-samples"):
        cell.argv[cell.argv.index(flag) + 1] = str(cell.where / flag.strip("-"))
    cell.argv = ["unshare", "-Urm", "sh", "-c", READ_ONLY, "sh", str(tmp_path / "old"), *cell.argv]
    with cell:
        cell.start()
        assert cell.wait() == 1, cell.said()
        report = json.loads(cell.out.read_text())
        assert report.get("spine_policy") is None and "old.bst" not in json.dumps(report)
        assert report["lost_records"] == ["argv", "inv"]
        assert f"lost: {tmp_path / 'old' / 'inv'}: Read-only" in cell.said().replace("[Errno 30] ", "")


def _stopped_in_the_wait(cell) -> None:
    cell.start()
    cell.built(".asked")
    cell.kill(INT)
    assert cell.wait() == 128 + INT and not cell.mark.exists()
    assert "partial build" not in cell.said() and "Traceback" not in cell.said()
    when = "the build started" if "bst" in cell.argv else "bga saw the script build"
    assert f"Interrupted before {when} (SIGINT)" in cell.said() and cell.left() == {}


@pytest.mark.parametrize("log", [True, False], ids=["logged", "no log"])
def test_a_ctrl_c_in_the_wait_for_a_lock_is_no_partial_build(tmp_path, log):
    cell, earlier = _cell(tmp_path, inhibit=True, patch=LONG_WAIT, log=log)
    with cell:
        _stopped_in_the_wait(cell)
        _untouched(earlier)


def test_nor_is_one_while_a_script_waits_for_it(tmp_path):
    """The lock is its shim's there, and the log that shim made says nothing of a build."""
    patch = "from tools import bst_run_wrapped as w\nwrite = w.write_bst_shim\ndef longer(where, *told):\n    path = write(where, *told)\n"
    patch += "    text = open(path).read().replace('sys.exit(shim_main', 'import tools.bst_run_wrapped as w\\nw.LOCK_WAIT_S = 1000.0\\nsys.exit(shim_main')\n"
    patch += "    open(path, 'w').write(text)\n    return path\nw.write_bst_shim = longer\n"
    cell, _earlier = _cell(tmp_path, inhibit=True, patch=patch, wrapper=WRAPPERS["wrapper"], seeded=False)
    with cell:
        _stopped_in_the_wait(cell)
        assert not cell.out.exists() and not cell.log.exists()
        assert {path.name for path in (tmp_path / "old").iterdir()} <= {"cpu", "host"}


@pytest.mark.parametrize("after", [False, True], ids=["before the pool opens", "once it is open"])
def test_a_ctrl_c_as_the_pool_opens_starts_no_build(tmp_path, after):
    cell, earlier = _cell(tmp_path, patch=f'hit(lifecycle.Pool, "__enter__", {int(INT)}, after={after})')
    with cell:
        cell.start()
        assert cell.wait() == 128 + INT and not cell.mark.exists(), cell.said()
        assert "partial build" not in cell.said() and "Interrupted before the build started" in cell.said()
        _untouched(earlier)


@pytest.mark.parametrize("seeded", [True, False])
def test_a_pool_that_cannot_open_costs_no_earlier_file(tmp_path, seeded):
    cell, earlier = _cell(tmp_path, seeded=seeded, patch=POOL_IS_FULL)
    with cell:
        cell.start()
        assert cell.wait() == 1 and not cell.mark.exists() and "No space left on device" in cell.said()
        _untouched(earlier)
        assert seeded or not list((tmp_path / "old").iterdir()) and not cell.log.exists()


def test_a_ctrl_c_and_then_a_refused_pool_is_an_interrupt(tmp_path):
    patch = POOL_IS_FULL.replace("raise", f"os.kill(os.getpid(), {int(INT)}); time.sleep(0.01); raise")
    cell, earlier = _cell(tmp_path, patch=patch)
    with cell:
        cell.start()
        assert cell.wait() == 128 + INT and "Interrupted before the build started" in cell.said(), cell.said()
        _untouched(earlier)


def test_a_sandboxs_row_alone_is_a_build_too(tmp_path):
    """No trace yet: the raw log this made is empty, and the report still reads it."""
    script = ROW_THEN_BUILD.replace("bst build", "../bin/bst build")
    raw = tmp_path / "raw"
    with Cell(tmp_path, wrapper=script, extra=("--raw-log", str(raw)), log=False, CELL_SECONDS="60") as cell:
        cell.start()
        cell.built()
        cell.kill(INT)
        assert cell.wait() == 128 + INT and cell.out.exists() and raw.exists(), cell.said()


def test_a_lost_row_file_leaves_no_read_set_trusted(tmp_path, monkeypatch):
    asked, inv = [], tmp_path / "inv"
    inv.write_text(OLD_ROW)

    def build(_project, _cmd, raw, **more):
        pathlib.Path(raw).write_text("START pid=2 ppid=1 ts=1.0 element=a.bst cmd=/usr/bin/cc\n")
        more["lost_books"].append((str(inv), OSError(5, "refused")))
        return 0

    real = tracer.load_and_summarize
    monkeypatch.setattr(tracer, "run_traced_build", build)
    monkeypatch.setattr(tracer, "load_and_summarize", lambda *a, **k: asked.append(k) or real(*a, **k))
    (tmp_path / "project.conf").write_text("name: p\n")
    argv = [
        "run",
        "--invocation-log",
        str(inv),
        str(tmp_path),
        str(tmp_path / "out.json"),
        "--",
        "bst",
        "build",
        "a.bst",
    ]
    tracer.main(argv)
    assert (asked[0]["invocation_log_path"], asked[0]["trace_short"]) == (None, True)


def _runs(cell) -> list:
    return list((cell.project / ".bga" / "runs").glob("*"))


#: The shim's own copy of the module, with BODY run in it first.
IN_THE_SHIM = """
from tools import bst_run_wrapped as w
write = w.write_bst_shim
def patched(where, *told):
    path = write(where, *told)
    text = open(path).read().replace("sys.exit(shim_main", "import errno, tools.bst_run_wrapped as w\\n"
        "BODY\\nsys.exit(shim_main")
    open(path, "w").write(text)
    return path
w.write_bst_shim = patched
"""
SHIMS_LOG_REFUSED = IN_THE_SHIM.replace(
    "BODY", "def no(self, line, wait): raise OSError(errno.ENOSPC, 'No space left on device')\\nw._Log.write = no"
)


@pytest.mark.parametrize("wrapper", [None, WRAPPERS["wrapper"]], ids=["direct", "script"])
def test_a_log_refused_at_its_first_line_leaves_no_snapshot(tmp_path, wrapper):
    patch = SHIMS_LOG_REFUSED if wrapper else FIRST_LINE_REFUSED
    with Cell(tmp_path, drive="snapshot", wrapper=wrapper, patch=patch) as cell:
        cell.start()
        assert cell.wait() == 1 and not cell.mark.exists(), cell.said()
        assert not _runs(cell) and "No space left on device" in cell.said(), cell.said()
        assert "report covers what had run" not in cell.said()


def test_a_log_refused_once_bst_runs_keeps_its_snapshot(tmp_path):
    with Cell(tmp_path, drive="snapshot", patch=BSTS_FIRST_LINE_REFUSED) as cell:
        cell.start()
        assert cell.wait() and len(_runs(cell)) == 1, cell.said()


def test_an_interrupt_before_the_build_leaves_no_snapshot(tmp_path):
    with Cell(tmp_path, drive="snapshot", patch=f'hit(lifecycle.Pool, "__enter__", {int(INT)})') as cell:
        cell.start()
        assert cell.wait() == 128 + INT and not cell.mark.exists()
        assert not _runs(cell) and "The capture was kept" not in cell.said(), cell.said()


def test_an_interrupted_build_is_still_a_partial_one(tmp_path):
    cell, _earlier = _cell(tmp_path, CELL_SECONDS="60")
    with cell:
        cell.start()
        cell.built()
        cell.kill(INT)
        assert cell.wait() == 128 + INT and "partial build" in cell.said()
        assert "old.bst" not in cell.out.read_text()


@pytest.mark.parametrize("trace, cuts", [("", 0), ("START pid=2 ppid=1 ts=1.0 element=a.bst cmd=/usr/bin/cc\n", 1)])
def test_a_missing_row_is_lost_only_beside_a_trace(tmp_path, monkeypatch, trace, cuts):
    """An all-cached build ran no sandbox, so none has lost its row."""
    seen = []
    monkeypatch.setattr(tracer.OpensReader, "finish", lambda self, _r: seen.append(self.unnamed_cuts) or {})
    (tmp_path / "trace.log").write_text(trace)
    tracer.load_and_summarize(str(tmp_path / "trace.log"), invocation_log_path=str(tmp_path / "none"))
    assert seen == [cuts]


def test_a_build_no_shim_saw_is_not_called_unstarted(tmp_path):
    """`bst` by its path, under the capture's `bwrap`: its sandboxes left a trace, and that is what was captured."""
    script = f"#!/bin/sh\n{A_SANDBOX_RAN}\n"
    cell, _earlier = _cell(tmp_path, wrapper=f"{script}../bin/bst build core.bst\n", CELL_SECONDS="60")
    with cell:
        cell.start()
        cell.built()
        cell.kill(INT)
        assert cell.wait() == 128 + INT and "partial build" in cell.said()
        assert json.loads(cell.out.read_text())["process_count"] == 1


def test_a_second_build_beside_one_that_never_started_is_a_build(tmp_path):
    """Exit 1: a killed shim fails its capture (UX-2683)."""
    script = "#!/bin/sh\nbst build core.bst &\nuntil [ -e $CELL_MARK.asked ]; do sleep 0.05; done\n"
    script += "bst build two.bst\nkill -KILL $!\nexit 0\n"
    cell, _earlier = _cell(tmp_path, inhibit=True, wrapper=script)
    with cell:
        cell.start()
        assert cell.wait() == 1 and cell.ended("two.bst") == "completed", cell.said()
        assert "without running `bst build`" not in cell.said() and "not captured: bst build two.bst" in cell.said()


@pytest.mark.parametrize("drive", ["capture", "snapshot"])
def test_a_build_no_shim_saw_after_a_shim_was_killed_is_kept(tmp_path, drive):
    script = "#!/bin/sh\nbst build core.bst &\nuntil [ -e $CELL_MARK.asked ]; do sleep 0.05; done\nkill -KILL $!\n"
    with Cell(tmp_path, drive=drive, wrapper=script + "../bin/bst build two.bst\n", extra=["--inhibit"]) as cell:
        for name in ("gnome-session-inhibit", "systemd-inhibit"):
            (cell.where / "bin" / name).write_text(HANGS)
            (cell.where / "bin" / name).chmod(0o755)
        cell.env["CELL_SECONDS"] = "0.1"
        cell.start()
        cell.wait()
        assert cell.ended("two.bst") == "completed" and "without running" not in cell.said(), cell.said()
        assert cell.logs() and (cell.out.exists() or _runs(cell))


def test_a_capture_killed_mid_build_leaves_no_earlier_record_beside_its_own(tmp_path):
    cell, earlier = _cell(tmp_path, CELL_SECONDS="60")
    with cell:
        cell.start()
        cell.built()
        cell.kill(signal.SIGKILL)
        cell.wait()
        left = {path.name for path in earlier if path.exists() and "old.bst" in path.read_text()}
        assert left == set(), "UX-3752: the earlier files are all aside, its report too"
        assert (cell.where / "out.json.bga-earlier").read_text() == earlier[cell.out]


def test_a_device_is_left_where_it_is(tmp_path):
    cell, _earlier = _cell(tmp_path)
    os.mkfifo(tmp_path / "fifo")
    cell.argv[cell.argv.index("--argv-log") + 1] = str(tmp_path / "fifo")
    with cell:
        cell.start()
        assert cell.wait() == 0 and (tmp_path / "fifo").is_fifo(), cell.said()


def test_a_directory_named_as_a_record_keeps_what_it_holds(tmp_path):
    cell, _earlier = _cell(tmp_path)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "precious.c").write_text("int x;\n")
    cell.argv[cell.argv.index("--argv-log") + 1] = str(tmp_path / "src")
    with cell:
        cell.start()
        cell.wait()
        assert (tmp_path / "src" / "precious.c").read_text() == "int x;\n"


@pytest.mark.parametrize("stopped", [False, True])
def test_a_shim_that_could_not_leave_its_mark_loses_no_build(tmp_path, stopped):
    """As in a mount namespace where the scratch is read-only: the log holds what `bst` said."""
    patch = IN_THE_SHIM.replace("BODY", "w._mark_begun = lambda _where: None")
    kw = {"wrapper": WRAPPERS["wrapper"], "patch": patch, "CELL_SECONDS": "60" if stopped else "0.1"}
    with Cell(tmp_path, drive="snapshot", **kw) as cell:
        cell.start()
        cell.built()
        if stopped:
            until(lambda: "fake build started" in cell.logs()[0].read_text())
            cell.kill(INT)
        assert cell.wait() == (128 + INT if stopped else 1), cell.said()
        assert "without running" not in cell.said() and "before the build started" not in cell.said()
        assert [path for run in _runs(cell) for path in run.glob("plane2.json")] and cell.logs()


def test_a_refused_log_beside_a_build_no_shim_saw_keeps_its_trace(tmp_path):
    script = f"#!/bin/sh\nbst build core.bst || {{ {A_SANDBOX_RAN}; ../bin/bst build core.bst; }}\n"
    with Cell(tmp_path, wrapper=script, patch=SHIMS_LOG_REFUSED, CELL_SECONDS="0.1") as cell:
        cell.start()
        assert cell.wait() == 1 and json.loads(cell.out.read_text())["process_count"] == 1, cell.said()


def test_an_interrupt_before_the_capture_proper_leaves_no_snapshot(tmp_path):
    with Cell(tmp_path, drive="snapshot", patch=f'hit(t, "_cpu_samples_path", {int(INT)})') as cell:
        cell.start()
        assert cell.wait() == 128 + INT and not cell.mark.exists() and not _runs(cell), cell.said()


def test_a_trace_whose_report_was_refused_keeps_its_snapshot(tmp_path):
    script = f"#!/bin/sh\n{A_SANDBOX_RAN}\n"
    patch = "def no(*_a, **_k): raise OSError(28, 'No space left on device')\nt._dump_report = no\n"
    kw = {"wrapper": f"{script}../bin/bst build core.bst\n", "patch": patch, "CELL_SECONDS": "60"}
    with Cell(tmp_path, drive="snapshot", **kw) as cell:
        cell.start()
        cell.built()
        cell.kill(INT)
        assert cell.wait() == 128 + INT and len(_runs(cell)) == 1, cell.said()


def test_an_earlier_sandboxs_stderr_is_not_this_ones(tmp_path):
    cell, _earlier = _cell(tmp_path)
    said = pathlib.Path(f"{cell.out}.diagnostics.jsonl.stderr")
    said.mkdir()
    (said / "7.stderr").write_text("old\n")
    cell.argv.insert(cell.argv.index("--jobserver"), "--diagnose")
    with cell:
        cell.start()
        assert cell.wait() == 0 and not (said / "7.stderr").exists(), cell.said()


def test_a_refused_log_beside_a_refused_disk_and_ctrl_c_still_has_its_report(tmp_path):
    script = f"#!/bin/sh\nbst build core.bst || {{ {A_SANDBOX_RAN}; ../bin/bst build core.bst; }}\n"
    with Cell(tmp_path, wrapper=script, patch=SHIMS_LOG_REFUSED, CELL_SECONDS="60") as cell:
        cell.start()
        cell.built()
        cell.kill(INT)
        assert cell.wait() == 128 + INT and json.loads(cell.out.read_text())["process_count"] == 1, cell.said()


@pytest.mark.parametrize("drive", ["capture", "snapshot"])
def test_a_script_that_ends_before_its_background_build_starts_keeps_the_log(tmp_path, drive):
    script = "#!/bin/sh\nbst build core.bst &\nuntil [ -e $CELL_MARK.asked ]; do sleep 0.05; done\nexit 0\n"
    extra = ["--inhibit"]
    with Cell(tmp_path, drive=drive, wrapper=script, extra=extra, CELL_SECONDS="0.1") as cell:
        for name in ("gnome-session-inhibit", "systemd-inhibit"):
            (cell.where / "bin" / name).write_text(HANGS)
            (cell.where / "bin" / name).chmod(0o755)
        cell.start()
        cell.wait()
        assert "without running" not in cell.said() and cell.logs(), cell.said()


def test_a_finished_build_no_shim_saw_beside_one_that_waits_is_reported(tmp_path):
    """Exit 1: a killed shim fails its capture (UX-2683)."""
    script = "#!/bin/sh\nbst build core.bst &\nuntil [ -e $CELL_MARK.asked ]; do sleep 0.05; done\n"
    script += f"{A_SANDBOX_RAN}\n../bin/bst build two.bst\nkill -KILL $!\nexit 0\n"
    cell, _earlier = _cell(tmp_path, inhibit=True, wrapper=script)
    with cell:
        cell.start()
        assert cell.wait() == 1 and json.loads(cell.out.read_text())["process_count"] == 1, cell.said()


def test_a_script_no_shim_heard_of_keeps_what_was_sampled(tmp_path):
    """Its `bst`, run by its path, may have built nothing: `--diagnose` was asked for to tell."""
    cell, earlier = _cell(tmp_path, wrapper="#!/bin/sh\n../bin/bst build core.bst\n", CELL_SECONDS="1.5")
    cell.argv.insert(cell.argv.index("--wrapped-log"), "--diagnose")
    with cell:
        cell.start()
        host = next(path for path in earlier if path.name == "host")
        assert cell.wait() == 2 and host.stat().st_size and "old.bst" not in host.read_text(), cell.said()
        assert pathlib.Path(f"{cell.out}.diagnostics.jsonl").exists()


def test_nor_does_a_refused_log_lose_it(tmp_path):
    """UX-3021: the same script after its shim's log was refused, everything cached. No report: bga saw no build."""
    script = "#!/bin/sh\nbst build core.bst || ../bin/bst build core.bst\n"
    cell, earlier = _cell(tmp_path, wrapper=script, patch=SHIMS_LOG_REFUSED, CELL_SECONDS="1.5")
    cell.argv.insert(cell.argv.index("--wrapped-log"), "--diagnose")
    with cell:
        cell.start()
        host = next(path for path in earlier if path.name == "host")
        assert cell.wait() == 1 and host.stat().st_size and "old.bst" not in host.read_text(), cell.said()
        assert pathlib.Path(f"{cell.out}.diagnostics.jsonl").exists() and "Traceback" not in cell.said()
        assert "the script ran to its end" in cell.said() and "bga saw no build start" in cell.said()
        assert f"lost: {cell.log}" in cell.said() and not cell.out.exists()
        aside = cell.where / "out.json.bga-earlier"  # UX-3752: beside these samples it would read as their build's
        assert aside.read_text() == earlier[cell.out] and str(aside) in cell.said()


@pytest.mark.parametrize("name", ["7.stderr", "x.txt"])
def test_what_a_sandbox_left_a_link_to_is_kept(tmp_path, name):
    cell, _earlier = _cell(tmp_path)
    said, precious = pathlib.Path(f"{cell.out}.diagnostics.jsonl.stderr"), tmp_path / "precious"
    precious.write_text("mine\n")
    said.mkdir()
    (said / name).symlink_to(precious)
    cell.argv.insert(cell.argv.index("--jobserver"), "--diagnose")
    with cell:
        cell.start()
        assert cell.wait() == 0 and precious.read_text() == "mine\n", cell.said()
        assert not os.path.lexists(said / name)


@pytest.mark.parametrize("body", ["true", "../bin/bst build core.bst"])
def test_a_snapshot_of_a_script_no_shim_heard_of_is_not_kept(tmp_path, body):
    with Cell(tmp_path, drive="snapshot", wrapper=f"#!/bin/sh\n{body}\n", CELL_SECONDS="0.1") as cell:
        cell.start()
        assert cell.wait() == 2 and not _runs(cell) and "without running" in cell.said(), cell.said()


HEADED = "echo 'INFO: Executing command: bst build core.bst' > ../log; ../bin/bst build core.bst >> ../log 2>&1"


@pytest.mark.parametrize("stopped", [False, True])
@pytest.mark.parametrize("body", ["../bin/bst build core.bst > ../log 2>&1", HEADED], ids=["plain", "headed"])
def test_the_log_a_script_wrote_itself_is_kept_and_reported(tmp_path, body, stopped):
    script = f"#!/bin/sh\n{body}\n"
    with Cell(tmp_path, wrapper=script, CELL_SECONDS="60" if stopped else "0.1") as cell:
        cell.start()
        cell.built()
        if stopped:
            cell.kill(INT)
        assert cell.wait() == (128 + INT if stopped else 0), cell.said()
        assert "fake build started" in cell.log.read_text() and cell.out.exists()


def test_a_fifo_a_script_puts_at_the_log_is_not_waited_for(tmp_path):
    with Cell(tmp_path, wrapper="#!/bin/sh\nmkfifo ../log\n../bin/bst build core.bst\n", CELL_SECONDS="0.1") as cell:
        cell.start()
        assert cell.wait() == 0 and cell.out.exists(), cell.said()


@needs_mount
def test_a_link_that_will_not_go_stops_no_build(tmp_path):
    cell, _earlier = _cell(tmp_path)
    said = pathlib.Path(f"{cell.out}.diagnostics.jsonl.stderr")
    said.mkdir()
    (said / "7.stderr").symlink_to(tmp_path / "precious")
    cell.argv.insert(cell.argv.index("--jobserver"), "--diagnose")
    cell.argv = ["unshare", "-Urm", "sh", "-c", READ_ONLY, "sh", str(said), *cell.argv]
    with cell:
        cell.start()
        cell.wait()
        assert cell.ended() == "completed" and cell.out.exists(), cell.said()


def test_an_interrupt_takes_no_log_from_a_build_that_goes_on(tmp_path):
    """In its own session and still loading, it has written nothing yet."""
    script = "#!/bin/sh\nsetsid nohup ../bin/bst build core.bst > ../log 2>&1 &\nexec sleep 60\n"  # dash drops a SIGINT that lands as it vforks (UX-3202)
    with Cell(tmp_path, wrapper=script, CELL_SECONDS="0.1", CELL_LATE_S="4") as cell:
        cell.start()
        cell.built(".loading.core.bst")
        cell.kill(INT)
        assert cell.wait() == 128 + INT and cell.log.exists(), cell.said()
        assert "nothing was left behind" not in cell.said()


def test_what_a_script_writes_over_a_killed_shims_log_is_kept(tmp_path):
    script = "#!/bin/sh\nbst build core.bst &\nuntil [ -e $CELL_MARK.asked ]; do sleep 0.05; done\nkill -KILL $!\n"
    script += "../bin/bst build two.bst > ../log 2>&1\n"
    cell, _earlier = _cell(tmp_path, inhibit=True, wrapper=script, CELL_SECONDS="60")
    with cell:
        cell.start()
        cell.built(".two.bst")
        until(lambda: "fake build" in cell.log.read_text())
        cell.kill(INT)
        assert cell.wait() == 128 + INT and "fake build" in cell.log.read_text(), cell.said()


BY_FIFO = "rm -f ../log; mkfifo ../log; ../bin/bst build two.bst"
GIVES_UP = "timeout 3 bst build core.bst\n"  # SIGTERM in the wait for a lock: that shim ends with no build


@pytest.mark.parametrize("body", ["../bin/bst build two.bst > ../log 2>&1", HEADED.replace("core", "two"), BY_FIFO])
def test_an_interrupt_after_a_shim_gave_up_keeps_what_the_script_wrote(tmp_path, body):
    cell, _earlier = _cell(tmp_path, inhibit=True, wrapper=f"#!/bin/sh\n{GIVES_UP}{body}\n", CELL_SECONDS="60")
    with cell:
        cell.start()
        cell.built(".two.bst")
        time.sleep(0.2)
        cell.kill(INT)
        assert cell.wait() == 128 + INT and cell.log.exists() and "partial build" in cell.said(), cell.said()


def test_an_interrupt_takes_no_log_from_a_build_that_still_loads_after_it(tmp_path):
    loads = "setsid nohup ../bin/bst build two.bst > ../log 2>&1 &\nexec sleep 60\n"
    cell, _earlier = _cell(tmp_path, inhibit=True, wrapper=f"#!/bin/sh\n{GIVES_UP}{loads}", CELL_LATE_S="3")
    with cell:
        cell.start()
        cell.built(".loading.two.bst")
        cell.kill(INT)
        assert cell.wait() == 128 + INT and cell.log.exists(), cell.said()


@pytest.mark.parametrize(
    "does", ["", "echo mine >> ../log", "cat ../log > ../new; mv ../new ../log"], ids=["none", "adds", "anew"]
)
@pytest.mark.parametrize("later", ["", "sleep 4; "], ids=["", "later"])
def test_a_log_is_no_build_only_as_its_shim_left_it(tmp_path, does, later):
    adds = f"(until [ -e $CELL_MARK.asked ]; do sleep 0.05; done; {later}{does}) &\n" if does else ""
    cell, _earlier = _cell(tmp_path, inhibit=True, wrapper=f"#!/bin/sh\n{adds}{GIVES_UP}wait\nexit 0\n")
    with cell:
        cell.start()
        assert cell.wait() == (0 if does else 2), cell.said()


@pytest.mark.parametrize("drive", ["capture", "snapshot"])
def test_a_build_under_ignored_signals_is_kept(tmp_path, drive):
    script = "#!/bin/sh\ntrap '' HUP INT TERM\nbst build core.bst\n"
    with Cell(tmp_path, drive=drive, wrapper=script, CELL_SECONDS="0.1") as cell:
        cell.start()
        cell.wait()
        assert cell.ended() == "completed" and "without running" not in cell.said(), cell.said()
        assert cell.logs() and (cell.out.exists() or _runs(cell))


def test_a_second_build_beside_a_shim_that_gave_up_is_one(tmp_path):
    script = "#!/bin/sh\ntimeout 3 bst build core.bst &\nuntil [ -e $CELL_MARK.asked ]; do sleep 0.05; done\n"
    cell, _earlier = _cell(
        tmp_path, inhibit=True, wrapper=f"{script}{A_SANDBOX_RAN}\nbst build two.bst\nwait\nexit 0\n"
    )
    with cell:
        cell.start()
        assert cell.wait() == 0 and json.loads(cell.out.read_text())["process_count"] == 1, cell.said()


def test_a_retry_after_a_refused_log_is_a_build(tmp_path):
    script = "#!/bin/sh\nbst build core.bst || ../bin/bst build core.bst 2>&1 | tee -a ../log\n"
    with Cell(tmp_path, wrapper=script, patch=SHIMS_LOG_REFUSED, CELL_SECONDS="0.1") as cell:
        cell.start()
        assert cell.wait() == 1 and cell.out.exists() and "Pipeline Summary" in cell.log.read_text(), cell.said()


def test_an_interrupted_script_no_shim_heard_of_keeps_its_samples(tmp_path):
    script = "#!/bin/sh\n../bin/bst build core.bst > ../mine.log\n"
    cell, earlier = _cell(tmp_path, wrapper=script, CELL_SECONDS="60")
    host = next(path for path in earlier if path.name == "host")
    with cell:
        cell.start()
        cell.built()
        until(lambda: host.stat().st_size and "old.bst" not in host.read_text())
        cell.kill(INT)
        assert cell.wait() == 128 + INT and host.stat().st_size, cell.said()
        assert "No report was written" in cell.said() and "nothing was left" not in cell.said()


def test_a_build_whose_log_the_script_removed_is_reported(tmp_path):
    with Cell(tmp_path, wrapper="#!/bin/sh\nbst build core.bst\nrm ../log\n", CELL_SECONDS="0.1") as cell:
        cell.start()
        assert cell.wait() == 0 and cell.out.exists() and "is not there" in cell.said(), cell.said()


@pytest.mark.parametrize("drive", ["capture", "snapshot"])
@pytest.mark.parametrize("stopped", [False, True])
def test_a_build_by_its_name_after_a_shim_gave_up_is_kept(tmp_path, drive, stopped):
    """Its own shim finds the log there and passes it through."""
    env = {"CELL_SECONDS": "60" if stopped else "0.1"}
    script = f"#!/bin/sh\n{GIVES_UP}bst build two.bst\n"
    with Cell(tmp_path, drive=drive, wrapper=script, extra=["--inhibit"], **env) as cell:
        for name in ("gnome-session-inhibit", "systemd-inhibit"):
            (cell.where / "bin" / name).write_text(HANGS)
            (cell.where / "bin" / name).chmod(0o755)
        cell.start()
        cell.built(".two.bst")
        if stopped:
            cell.kill(INT)
        cell.wait()
        assert "without running" not in cell.said() and "before bga saw" not in cell.said(), cell.said()
        assert cell.out.exists() if drive == "capture" else [*_runs(cell)[0].glob("plane2.json")]
