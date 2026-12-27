"""UX-1931, with UX-1825 and UX-2432: one owner takes SIGHUP, SIGINT and SIGTERM from a capture's entry to its exit.

Each cell is a whole capture over `tests/capture_cells.py`'s fake `bst`, whose casd ignores all three."""

import ast
import collections
import contextlib
import json
import os
import signal
import subprocess
import sys
import textwrap
import threading
import types

import pytest

from tests import capture_cells, checkpoint_walk
from tests.capture_cells import Cell
from tools import bst_native_build_tracer as tracer
from tools import capture_owner, process_tree
from tools.jobserver import _io

HUP, INT, TERM = signal.SIGHUP, signal.SIGINT, signal.SIGTERM
OWNED = (HUP, INT, TERM)


def _whole(cell):
    """What every interrupted capture owes: nothing left running, `bst` ended before the pool, status files whole."""
    assert cell.left() == {}
    assert cell.ended() == "stopped", "bst was not let stop by itself"
    assert cell.bst_ended_before_the_pool()
    assert set(cell.books()) == {"jobserver_status.json", "jobserver_broker_status.json"}
    assert "Pipeline Summary" in cell.log.read_text(), "bst's closing summary was lost"
    assert cell.scratch() == []


@pytest.mark.parametrize("gap", [None, 0.0, 0.001])
def test_a_closed_terminal_ends_the_capture_with_its_books(tmp_path, gap):
    """UX-1825, UX-2432: the kernel's SIGHUP and a second 0-1 ms later, on a terminal that is already gone."""
    with Cell(tmp_path) as cell:
        master = cell.on_terminal()
        cell.built()
        os.close(master)
        if gap is not None:
            capture_cells.time.sleep(gap)
            cell.kill(HUP)
        assert cell.wait() == 128 + HUP
        _whole(cell)


def test_a_sighup_on_a_live_terminal_is_named(tmp_path):
    with Cell(tmp_path) as cell:
        cell.start()
        cell.built()
        cell.kill(HUP)
        assert cell.wait() == 128 + HUP
        assert "Interrupted (SIGHUP). Analyzing what was captured" in cell.said()
        _whole(cell)


def test_nohup_keeps_its_sighup_ignored(tmp_path):
    with Cell(tmp_path, CELL_SECONDS="1.5") as cell:
        cell.start(preexec_fn=lambda: signal.signal(HUP, signal.SIG_IGN))
        cell.built()
        cell.kill(HUP)
        assert cell.wait() == 0
        assert cell.ended() == "completed"


def test_the_second_sigterm_of_a_pair_does_not_escalate(tmp_path):
    """`timeout` signals its child and then its own group: two SIGTERMs within a millisecond are one request."""
    with Cell(tmp_path, CELL_STOP_S="1") as cell:
        cell.start()
        cell.built()
        cell.kill(TERM, TERM, gap=0.001)
        assert cell.wait() == 128 + TERM
        assert "sending SIGTERM" not in cell.said()
        _whole(cell)


@pytest.mark.parametrize("wrapper", [None, "#!/bin/sh\nbst build core.bst\n"], ids=["direct", "wrapper"])
def test_a_signal_another_thread_took_stops_a_silent_build(tmp_path, wrapper):
    """Attack 1: a stopped capture's SIGHUP goes to any thread; the main one is asleep over a `bst` that prints nothing."""
    with Cell(tmp_path, wrapper=wrapper, patch=capture_cells.OPEN_THREAD) as cell:
        cell.start()
        cell.built()
        cell.kill_another_thread(HUP)
        assert cell.wait() == 128 + HUP
        assert cell.ended() == "stopped", "the whole build ran on before the signal was seen"
        assert cell.left() == {}


def test_a_sighup_in_the_gzip_leaves_a_whole_archive(tmp_path):
    with Cell(tmp_path, mode="graceful", drive="snapshot", patch=capture_cells.SLOW_GZIP, CELL_SECONDS="0.1") as cell:
        cell.start()
        cell.built(".gzip")
        cell.kill(HUP, HUP, gap=0.001)
        assert cell.wait() == 128 + HUP
        logs = sorted(path.name for path in cell.where.rglob("plane2.log*"))
        assert logs == ["plane2.log.gz"]
        assert cell.said().count("SIGHUP") == 1 and "bga: SIGHUP came once the work was over" in cell.said()


#: The thread's archive failed, so the snapshot packs the log itself, for longer than any test waits.
FALLBACK = """
bga_snapshot.RawLogCompressor.finish = lambda self: self.abandon()
real = bga_snapshot._compress_raw_log
def slow(*_args, **_more):
    open(mark + ".gzip", "w").close()
    [time.sleep(0.2) for _ in range(500)]
def pack(snapshot):
    bga_snapshot.shutil.copyfileobj = slow
    real(snapshot)
bga_snapshot._compress_raw_log = pack
"""


def test_a_ctrl_c_ends_the_snapshots_own_packing(tmp_path):
    with Cell(tmp_path, drive="snapshot", patch=FALLBACK, CELL_SECONDS="0.1") as cell:
        cell.start()
        cell.built(".gzip")
        cell.kill(INT)
        assert cell.wait() == 128 + INT
        assert [path.name for path in cell.where.rglob("plane2.log*")] == ["plane2.log"]


def test_a_ctrl_c_between_the_capture_and_its_gzip_keeps_the_archive(tmp_path):
    """The snapshot's own span from the capture's return to the gzip is held."""
    patch = """
real = bga_snapshot.progress.set_on_raw_log_ready
bga_snapshot.progress.set_on_raw_log_ready = lambda fn: (real(fn), fn is None and os.kill(os.getpid(), 2))
"""
    with Cell(tmp_path, drive="snapshot", patch=patch, CELL_SECONDS="0.1") as cell:
        cell.start()
        assert cell.wait() == 128 + INT
        assert [path.name for path in cell.where.rglob("plane2.log*")] == ["plane2.log.gz"]


@pytest.mark.parametrize("drive", ["capture", "snapshot"])
def test_a_hangup_waits_for_the_report(tmp_path, drive):
    """CUTTABLE: a SIGHUP as the report is written, or as a snapshot closes its tail, is recorded and the work goes on."""
    patch = 'hit(t, "_dump_report", 1)' if drive == "capture" else 'hit(bga_snapshot, "_close_tail", 1)'
    with Cell(tmp_path, drive=drive, patch=patch, CELL_SECONDS="0.1") as cell:
        cell.start()
        assert cell.wait() == 128 + HUP
        if drive == "capture":
            assert json.loads(cell.out.read_text())["wrapped_command_exit_code"] == 0
        else:
            assert [json.loads(path.read_text())["complete"] for path in cell.where.rglob("tail.json")] == [True]


def test_a_signal_as_the_build_starts_still_lets_it_stop(tmp_path):
    """From the pool on nothing raises between two named spans: here `start_build` had not handed its process over."""
    patch = """
real = t.start_build
def start(*args, **more):
    proc = real(*args, **more)
    while not os.path.exists(mark): time.sleep(0.01)
    os.kill(os.getpid(), 15)
    time.sleep(0.01)
    return proc
t.start_build = start
"""
    with Cell(tmp_path, patch=patch, log=False) as cell:
        cell.start()
        assert cell.wait() == 128 + TERM
        assert cell.ended() == "stopped" and cell.left() == {}


def test_a_signal_ends_the_wait_for_a_show_beside_the_build(tmp_path):
    """The build ended first and its `bst show` runs on: that wait is held, and polls for a signal."""
    patch = """
import functools
from tools.bst_show_beside import ShowBeside
t.show_beside_for = lambda project, cmd, *_: ShowBeside(
    project, 4, functools.partial(t.read_jobserver_bst_show, project, cmd), lambda *_: {})
"""
    with Cell(tmp_path, mode="slowshow", patch=patch, plan=False, CELL_SECONDS="0.1") as cell:
        cell.start()
        cell.built(".ended.core.bst")
        capture_cells.time.sleep(0.5)
        cell.kill(TERM)
        began = capture_cells.time.monotonic()
        assert cell.wait() == 128 + TERM
        assert capture_cells.time.monotonic() - began < 40, "the show was waited out"
        assert cell.left() == {}


def test_a_hangup_after_a_ctrl_c_does_not_escalate(tmp_path):
    """A SIGHUP after the first signal is no press: the terminal closing behind a Ctrl-C asks for nothing more."""
    with Cell(tmp_path, CELL_STOP_S="2.5") as cell:
        cell.start()
        cell.built()
        cell.kill(INT, HUP, gap=1.2)
        assert cell.wait() == 128 + INT
        assert "sending SIGTERM" not in cell.said()
        _whole(cell)


def test_a_second_ctrl_c_ends_one_stage_and_not_the_next(tmp_path):
    """`bst` ignores SIGINT and needs 1.5 s to stop at the SIGTERM the second one brings."""
    with Cell(tmp_path, mode="slow", CELL_STOP_S="1.5") as cell:
        cell.start()
        cell.built()
        cell.kill(INT, INT, gap=1.2)
        assert cell.wait() == 128 + INT
        assert "sending SIGTERM" in cell.said() and "sending SIGKILL" not in cell.said()
        _whole(cell)


@pytest.mark.parametrize("first", ["hangup", "SIGTERM", "Ctrl-C, hangup", "Ctrl-C"])
def test_a_bst_on_the_terminal_is_asked_only_by_a_ctrl_c(tmp_path, first):
    """With no pipe of ours `bst` answers SIGINT with a prompt: one nobody can answer would hold the stop for the grace.
    The fake "asks" and hears no SIGTERM after a SIGINT; "slow" stops at the SIGTERM alone, "graceful" at the SIGINT."""
    mode = {"Ctrl-C": "graceful", "Ctrl-C, hangup": "slow"}.get(first, "asks")
    with Cell(tmp_path, mode=mode, log=False) as cell:
        master = cell.on_terminal()
        cell.built()
        if first.startswith("Ctrl-C"):
            os.write(master, b"\x03")
            capture_cells.time.sleep(1.2)
        if "hangup" in first:
            master = os.close(master)
        elif first == "SIGTERM":
            cell.kill(TERM)
        assert cell.wait() == 128 + {"h": HUP, "S": TERM, "C": INT}[first[0]]
        assert cell.ended() == "stopped" and cell.bst_ended_before_the_pool() and cell.left() == {}
        if master is not None:
            os.close(master)


@pytest.mark.parametrize("patch", ["", capture_cells.KEEPER], ids=["", "keeper"])
@pytest.mark.parametrize("sig", [HUP, TERM])
def test_a_bst_told_not_to_ask_is_sent_sigint_first(tmp_path, patch, sig):
    """`--no-interactive`: it answers SIGINT by stopping, with its summary, and SIGTERM by dying."""
    with Cell(tmp_path, log=False, patch=patch, flags=("--no-interactive",)) as cell:
        master = cell.on_terminal()
        cell.built()
        cell.kill(sig)
        assert cell.wait() == 128 + sig
        os.close(master)
        assert cell.ended() == "stopped" and cell.bst_ended_before_the_pool() and cell.left() == {}


def test_a_hangup_under_the_keeper_leaves_no_keeper(tmp_path):
    """UX-2432, `--bst-patch jobserver`: the keeper is bst's parent, in a session of its own."""
    with Cell(tmp_path, patch=capture_cells.KEEPER) as cell:
        master = cell.on_terminal()
        cell.built()
        assert [line for line in capture_cells.tagged(cell.tag).values() if "jobserver/keeper.py" in line]
        os.close(master)
        assert cell.wait() == 128 + HUP
        _whole(cell)


@pytest.mark.parametrize("shell", ["bash", "sh"])
def test_a_wrapper_stops_at_the_build_the_signal_ended(tmp_path, shell):
    """Attack 9: a shell goes on to its next command after a child that exited 130, not after one a signal killed."""
    wrapper = f"#!/usr/bin/env {shell}\nbst build core.bst\n: > $CELL_MARK.on\nbst build second.bst\n"
    with Cell(tmp_path, wrapper=wrapper) as cell:
        cell.start()
        cell.built()
        cell.kill(INT)
        assert cell.wait() == 128 + INT
        assert cell.ended() == "stopped"
        assert not os.path.exists(f"{cell.mark}.on"), "the wrapper went on to its next command"
        assert cell.left() == {}


@pytest.mark.parametrize("shell", ["bash", "sh"])
def test_a_build_a_script_put_in_the_background_is_told_to_stop(tmp_path, shell):
    """The shell starts it with SIGINT ignored, so its shim passes none on: `bst` gets ours."""
    with Cell(tmp_path, wrapper=f"#!/usr/bin/env {shell}\nbst build core.bst &\nwait\n") as cell:
        cell.start()
        cell.built()
        cell.kill(INT)
        assert cell.wait() == 128 + INT  # well inside the grace of 300 s
        assert cell.ended() == "stopped"
        assert cell.left() == {}


#: The capture's last word comes once a late shim has woken.
LATE_END = "name = t._interrupt_name\nt._interrupt_name = lambda: time.sleep(1.5) or name()\n"


@pytest.mark.parametrize("wrapper", ["bst build core.bst &", "setsid bst build core.bst &"])
def test_a_shim_still_starting_at_the_stop_starts_no_bst(tmp_path, wrapper):
    """The shell is gone and nothing was recorded yet: the shim finds the stop's mark, or the sweep finds the shim."""
    patch = capture_cells.slow_shim(before=30 if "setsid" in wrapper else 0.5) + LATE_END
    with Cell(tmp_path, wrapper=f'#!/bin/bash\n{wrapper}\n: > "$CELL_MARK.w"\nwait\n', patch=patch) as cell:
        cell.start()
        cell.built(".w")
        cell.built(".shim")
        cell.kill(INT)
        assert cell.wait() == 128 + INT
        assert cell.left() == {} and "started for itself" not in cell.said()
        assert not cell.mark.exists(), "a build was started for a capture that stops"
        assert ("was not started." in cell.said()) == ("setsid" not in wrapper)


@pytest.mark.parametrize("late", ["0.7", "0.85"])  # the second: 1 s after its shim could hear, `bst` just does
def test_a_build_its_shim_starts_after_the_signal_is_told_to_stop(tmp_path, late):
    """Recorded and past the mark at the signal, and `bst` hears no SIGINT until it has loaded, nor just after."""
    wrapper = '#!/bin/bash\nbst build core.bst &\n: > "$CELL_MARK.w"\nwait\n'
    with Cell(tmp_path, wrapper=wrapper, patch=capture_cells.slow_shim(after=0.7), CELL_LATE_S=late) as cell:
        cell.start()
        cell.built(".past")
        assert not cell.mark.exists()
        cell.kill(INT)
        assert cell.wait() == 128 + INT  # well inside the grace of 300 s
        assert cell.ended() == "stopped" and cell.left() == {}


def test_a_build_passed_through_in_the_background_is_told_once_it_hears(tmp_path):
    """The second build is in the shell's group, whose SIGINT came while it still ignored it."""
    wrapper = "#!/bin/bash\nbst build core.bst &\nwhile [ ! -e $CELL_MARK.core.bst ]; do sleep 0.05; done\n"
    wrapper += "sleep 0.5\n"  # past core's first moments, when a SIGINT hangs it
    with Cell(tmp_path, wrapper=wrapper + "bst build second.bst &\nwait\n", CELL_LATE_S="1") as cell:
        cell.start()
        cell.built(".loading.second.bst")
        cell.kill(INT)
        assert cell.wait() == 128 + INT  # well inside the grace of 300 s
        assert (cell.ended(), cell.ended("second.bst")) == ("stopped", "stopped") and cell.left() == {}


@pytest.mark.parametrize("late", ["the next one", "one starting"])
def test_no_build_starts_after_the_one_signal(tmp_path, late):
    """A script that traps SIGINT goes on to its next build; one with two at once has the second shim still starting."""
    wrapper = "#!/bin/bash\ntrap : INT\nbst build core.bst\nbst build second.bst\n"
    if late == "one starting":
        wrapper = "#!/bin/bash\nbst build core.bst &\nwhile [ ! -e $CELL_MARK.core.bst ]; do sleep 0.05; done\n"
        wrapper += "bst build second.bst &\n: > $CELL_MARK.w\nwait\n"
    with Cell(tmp_path, wrapper=wrapper, patch=capture_cells.slow_shim(before=0.5), CELL_STOP_S_core="1.5") as cell:
        cell.start()
        cell.built(".w" if late == "one starting" else "")
        cell.kill(INT)
        assert cell.wait() == 128 + INT
        assert cell.ended() == "stopped" and cell.left() == {}
        assert not os.path.exists(f"{cell.mark}.second.bst"), "it was started, and the stop waits for it"


def test_a_report_that_fails_after_the_signal_keeps_its_status(tmp_path):
    """Attack 10: the report's directory is gone by the time it is written."""
    with Cell(tmp_path) as cell:
        (cell.where / "gone").mkdir()
        cell.argv[cell.argv.index(str(cell.out))] = str(cell.where / "gone" / "out.json")
        cell.start()
        cell.built()
        (cell.where / "gone").rename(cell.where / "elsewhere")
        cell.kill(TERM)
        assert cell.wait() == 128 + TERM
        assert "Interrupted (SIGTERM)" in cell.said() and "the report could not be written to" in cell.said()
        assert cell.left() == {}


def _entry(body: str, **popen) -> subprocess.Popen:
    """`body`'s lines as the body of a process entry of its own."""
    code = "import os, signal, sys, time\nfrom tools import capture_owner as c\ndef body():\n"
    code += textwrap.indent(textwrap.dedent(body), "    ") + "\nsys.exit(c.entry(body, process=True))"
    env = {**os.environ, "PYTHONPATH": str(capture_cells.REPO)}
    env.pop("PYTHONUNBUFFERED", None)
    more = {"preexec_fn": capture_cells.dispositions, "stderr": subprocess.PIPE, "text": True, **popen}
    return subprocess.Popen([sys.executable, "-c", code], env=env, **more)


@pytest.mark.parametrize("ending", ["return 0", "sys.exit(2)", "raise OSError(28, 'full')", "sys.exit('why')"])
def test_nothing_the_body_ends_in_replaces_the_first_signals_status(ending):
    """Attack 10, at `entry`: a SIGHUP recorded, then each way a body can end."""
    held = "c.current().mode = c.CUTTABLE\nos.kill(os.getpid(), signal.SIGHUP)\n"
    proc = _entry(held + ending)
    said = proc.communicate(timeout=60)[1]
    assert proc.returncode == 128 + HUP
    assert ("full" in said) == ("full" in ending) and ("why" in said) == ("why" in ending)


@pytest.mark.parametrize("first, second", [(TERM, INT), (TERM, HUP), (INT, TERM), (HUP, INT), (None, TERM)])
def test_a_signal_after_the_owner_left_does_not_replace_the_first(first, second):
    """UX-2965: the handlers were given back though the status was decided. With no first signal its default is right."""
    sent = f"os.kill(os.getpid(), {int(first)})" if first else "pass"
    proc = _entry(
        f"""
        leave = c.Owner.leave
        c.Owner.leave = lambda self: (leave(self), os.kill(os.getpid(), {int(second)}), time.sleep(0.01))
        c.current().mode = c.HELD
        {sent}
        """
    )
    proc.communicate(timeout=60)
    assert proc.returncode == (128 + first if first else -second)


def test_a_program_that_goes_on_after_an_interrupted_entry_can_enter_again():
    """Its children start with the three as they were, too."""
    proc = _entry(
        """
        def body(sig):
            c.current().mode = c.HELD
            os.kill(os.getpid(), sig)
        import subprocess
        c.current().live = False  # as after an entry of its own
        for sig in c.SIGNALS:
            signal.signal(sig, signal.SIG_DFL)
        got = [c.entry(lambda: body(sig), process=True) for sig in (15, 2)]
        mask = subprocess.run(["grep", "SigIgn", "/proc/self/status"], capture_output=True, text=True).stdout.split()[1]
        print(got, int(mask, 16) & 0x4003, file=sys.stderr)
        """
    )
    assert "[143, 130] 0\n" in proc.communicate(timeout=60)[1]


@pytest.mark.parametrize("again", [False, True], ids=["one entry", "another after it"])
def test_a_program_that_goes_on_after_an_interrupted_entry_hears_its_signals(again):
    """Once an exit would be over; a second entry gives back what the first left."""
    proc = _entry(
        f"""
        def body(sig):
            c.current().mode = c.HELD
            sig and os.kill(os.getpid(), sig)
        c.current().live = False  # as after an entry of its own
        for sig in c.SIGNALS:
            signal.signal(sig, signal.SIG_DFL)
        got = [c.entry(lambda: body(2), process=True)] + [c.entry(lambda: body(0), process=True)] * {again}
        os.kill(os.getpid(), 15)
        time.sleep(1.2)
        print(got, file=sys.stderr, flush=True)
        os.kill(os.getpid(), 15)
        time.sleep(5)
        """
    )
    said = proc.communicate(timeout=60)[1]
    assert ("[130, 0]" if again else "[130]") in said and proc.returncode == -15


def test_an_entry_that_ignores_all_three_is_found_until_it_leaves(handlers):
    """UX-3082: an owner is known by its handler, and there was none."""
    for sig in OWNED:
        signal.signal(sig, signal.SIG_IGN)
    seen = []
    assert capture_owner.entry(lambda: seen.extend([capture_owner.current(), capture_owner.current()]) or 5) == 5
    assert seen[0] is seen[1] and isinstance(capture_owner.current(), capture_owner._Unowned)


def test_a_signal_while_the_last_output_waits_changes_nothing(tmp_path):
    """Attack 11: SIGTERM, a report no reader takes, then a SIGINT once the body is over."""
    reader, writer = os.pipe()
    os.set_blocking(writer, False)
    with pytest.raises(BlockingIOError):
        while True:
            os.write(writer, b"p" * 4096)
    os.set_blocking(writer, True)
    over = tmp_path / "over"
    proc = _entry(
        f"""
        try:
            print("up", file=sys.stderr, flush=True)
            [time.sleep(0.2) for _ in range(300)]
        except KeyboardInterrupt:
            pass
        print("r" * 5000)
        open({str(over)!r}, "w").close()
        """,
        stdout=writer,
    )
    try:
        assert proc.stderr.readline() == "up\n"
        proc.send_signal(TERM)
        capture_cells.until(over.exists)
        capture_cells.time.sleep(1.2)  # into the flush, and past the first one's twins
        assert proc.poll() is None
        proc.send_signal(INT)
        assert "Traceback" not in proc.communicate(timeout=40)[1]  # not the 60 s a report waits
        assert proc.returncode == 128 + TERM
    finally:
        proc.kill()
        os.close(reader)
        os.close(writer)


def test_a_signal_while_the_interpreter_exits_says_nothing():
    """The status is decided: a callback the body registered runs after the owned signals are ignored."""
    proc = _entry("import atexit; atexit.register(lambda: (os.kill(os.getpid(), signal.SIGINT), time.sleep(0.01)))")
    assert proc.communicate(timeout=60)[1] == ""
    assert proc.returncode == 0


@pytest.mark.parametrize("before", [0, 1])
def test_the_subreaper_flag_goes_back_to_what_it_was(before):
    code = f"""
import ctypes, os, signal
from tools import capture_owner as c
def flag():
    value = ctypes.c_int()
    ctypes.CDLL(None).prctl(37, ctypes.byref(value), 0, 0, 0)
    return value.value
ctypes.CDLL(None).prctl(36, {before}, 0, 0, 0)
seen = []
def body():
    with c.current().held():
        os.kill(os.getpid(), signal.SIGTERM)
        seen.append(flag())
status = c.entry(body, process=True)
print(status, seen, flag())"""
    env = {**os.environ, "PYTHONPATH": str(capture_cells.REPO)}
    done = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=60)
    assert done.stdout == f"{128 + TERM} [1] {before}\n", done.stderr


def test_a_swallowed_signal_starts_no_build():
    """A Ctrl-C a finalizer swallowed before the build counts all the same: `opened` raises at once."""
    proc = _entry(
        """
        class Finalized:
            def __del__(self):
                os.kill(os.getpid(), signal.SIGINT)
                time.sleep(0.01)
        Finalized()
        c.current().opened(print, "the build began", file=sys.stderr)
        """
    )
    said = proc.communicate(timeout=60)[1]
    assert proc.returncode == 128 + INT
    assert "the build began" not in said


@pytest.fixture
def handlers():
    before = {sig: signal.getsignal(sig) for sig in OWNED}
    yield before
    for sig, handler in before.items():
        signal.signal(sig, handler)


def test_a_library_caller_gets_its_handlers_back(handlers):
    mine = {sig: (lambda *_: None) for sig in OWNED}
    for sig, handler in mine.items():
        signal.signal(sig, handler)
    seen = []

    @tracer._owned
    def run(late):
        seen.append(capture_owner.current().live)
        if late:  # recorded, and past the capture's own last look
            capture_owner.current().mode = capture_owner.HELD
            os.kill(os.getpid(), TERM)
        return 7

    assert run(False) == 7
    with pytest.raises(tracer.CaptureInterrupted):
        run(True)
    assert seen == [True, True]
    assert {sig: signal.getsignal(sig) for sig in OWNED} == mine
    assert not capture_owner.current().live


def test_no_owner_is_found_off_the_main_thread(handlers):
    owner, found = capture_owner.Owner(), []
    owner.install()
    try:
        assert capture_owner.current() is owner
        thread = threading.Thread(target=lambda: found.append(capture_owner.current()))
        thread.start()
        thread.join()
        assert found[0] is not owner and found[0].opened(len, "ab") == 2
    finally:
        owner.leave()


@pytest.mark.skipif(
    sys.version_info < (3, 12), reason="sys.monitoring is 3.12+; the 3.12-3.14 cells run the check-point walk"
)
def test_a_signal_at_every_check_point_of_a_span_is_raised_in_it_or_recorded(handlers):
    """No check point where a signal leaves the mode open or raises past the `try` around the span."""
    state = {}

    def spans():
        owner = state["owner"] = capture_owner.Owner()
        owner.live, state["escaped"] = True, False
        signal.signal(TERM, owner._on)
        try:
            try:
                owner.opened(len, "abc")
                owner.cut(sum, range(3))
                with owner.held():
                    sum(range(3))
            except KeyboardInterrupt:
                pass
            sum(range(2))
        except KeyboardInterrupt:
            state["escaped"] = True

    def judge(_mode, _plan, raised):
        wrong = [state["escaped"] and "escaped", raised and f"raised {raised!r}"]
        wrong.append(state["owner"].mode is not capture_owner.HELD and "the mode was left open")
        return ", ".join(filter(None, wrong)) or None

    assert checkpoint_walk.walk(spans, judge, (TERM,), storms=False, modes=("main",)) == []


@pytest.mark.skipif(
    sys.version_info < (3, 12), reason="sys.monitoring is 3.12+; the 3.12-3.14 cells run the check-point walk"
)
def test_a_signal_at_every_check_point_of_an_entry_is_its_status(handlers):
    """From `install` to the last handler given back: the caller's own handler, or 128 + the signal, never a raise."""
    state = {}

    def body():
        with contextlib.suppress(KeyboardInterrupt):
            capture_owner.current().cut(sum, range(3))
        return 0

    def region():
        state["status"] = capture_owner.entry(body)

    def armed():
        state.update(mine=[], status=None)
        for sig in OWNED:
            signal.signal(sig, mine)

    def mine(signum, _frame):
        state["mine"].append(signum)

    def judge(_mode, plan, raised):
        landed, status, kept = len(state["mine"]), state["status"], signal.getsignal(TERM) is mine
        armed()
        if raised is not None or not kept:
            return f"raised {raised!r}, the caller's handler {'kept' if kept else 'lost'}"
        fits = {(1, 0), (0, 128 + TERM)} if plan.startswith("one") else {(landed, 128 + TERM), (max(landed, 1), 0)}
        return None if (landed, status) in fits else f"{landed} to the caller, status {status}"

    armed()
    assert checkpoint_walk.walk(region, judge, (TERM,), storms=False, modes=("main",)) == []


def test_a_storm_of_signals_leaves_nothing_behind(tmp_path):
    """Seeded: 1-3 of the three at random times over direct, wrapped and snapshot captures, one with its status write
    refused, one on a terminal that closes; `capture_cells._wrong_status` says what it accepts. `python3 -m tests.capture_cells 300 4` is the long one."""
    assert capture_cells.storm(tmp_path, 12, workers=3) == []


@pytest.mark.parametrize(
    "ref", ["<function KeyedRef.remove at 0x7f>", "<function _get_module_lock.<locals>.cb at 0x7f>"]
)
def test_the_storm_counts_no_signal_an_import_swallowed(tmp_path, ref):
    """Python runs on from a SIGINT there: the first the capture heard is the next, and of a SIGINT and a SIGHUP 0.5 ms apart either."""
    said = f'Exception ignored in: {ref}\nTraceback (most recent call last):\n  File "<frozen importlib._bootstrap>", line 198, in cb\n'
    said += "KeyboardInterrupt: \nCompiling the trace hook...\n"
    with Cell(tmp_path, wrapper="") as cell:

        def wrong(status, said):
            return capture_cells._wrong_status(cell, "wrapper", [INT, INT, HUP], [0.34, 1.1, 0.0005], status, said, 0.0)

        assert not wrong(129, said) and not wrong(130, said)
        assert wrong(143, said) and wrong(129, "Compiling the trace hook...\n")
        said = "Compiling the trace hook...\n" + said.replace("Compiling the trace hook...\n", "")  # its shim's
        assert not wrong(130, said) and wrong(129, said)
        assert not capture_cells._wrong_status(cell, "wrapper", [INT], [0.34, 1.1, 0.0005], 130, said, 0.0)


#: UX-2964: the owner only notes when its handler ran, so one capture hears many.
NOTES = """
from tools import capture_owner
def note(self, _signum, _frame):
    with open(mark + ".heard", "a") as handle:
        handle.write(f"{time.monotonic()}\\n")
capture_owner.Owner._on = note
"""


def _threads(pid) -> dict:
    """`{thread: those of the three it blocks}` of `pid`, the main thread under its pid."""
    held = {}
    for task in os.listdir(f"/proc/{pid}/task"):
        with (
            contextlib.suppress(FileNotFoundError, ProcessLookupError),
            open(f"/proc/{pid}/task/{task}/status") as rows,
        ):
            mask = next(int(row.split()[1], 16) for row in rows if row.startswith("SigBlk"))
            held[int(task)] = {sig for sig in OWNED if mask >> (sig - 1) & 1}
    return held


@pytest.mark.parametrize("plan", [True, False], ids=["a broker", "a show beside"])
def test_a_stopped_captures_signal_is_handled_as_it_continues(tmp_path, plan):
    """UX-2964: the first thread that runs after a SIGCONT takes a signal, unless it blocks it."""
    extra = ("--cpu-samples", str(tmp_path / "cpu"), "--host-samples", str(tmp_path / "host"))
    with Cell(tmp_path, patch=NOTES, plan=plan, extra=extra) as cell:
        cell.start()
        cell.built()
        pid, late = cell.proc.pid, []
        heard = cell.where / "mark.heard"
        for turn in range(50):
            cell.kill(signal.SIGSTOP)
            capture_cells.until(lambda: open(f"/proc/{pid}/stat").read().rpartition(")")[2].split()[0] == "T")
            cell.kill(INT)
            began = capture_cells.time.monotonic()
            cell.kill(signal.SIGCONT)
            capture_cells.until(lambda turn=turn: heard.exists() and heard.read_text().count("\n") > turn)
            late.append(float(heard.read_text().splitlines()[-1]) - began)
        assert [gap for gap in late if gap > 0.1] == [], late
        threads = _threads(pid)
        assert threads.pop(pid) == set() and len(threads) >= 5, threads
        assert all(blocked == set(OWNED) for blocked in threads.values()), threads


def test_the_shows_child_blocks_none_of_them(tmp_path):
    with Cell(tmp_path, mode="slowshow", plan=False) as cell:
        cell.start()
        cell.built()

        def free():
            shows = [pid for pid, line in capture_cells.tagged(cell.tag).items() if " show " in line and "bst" in line]
            held = [_threads(pid) for pid in shows]
            return held and all(threads and not any(threads.values()) for threads in held)

        # the build's mark is up while the show beside it, with bst's argv already, may still have to give the block up
        capture_cells.until(free, 20)


def test_a_child_of_such_a_thread_is_as_one_of_the_main_threads():
    look = ["grep", "-E", "Sig(Blk|Ign)|PPid", "/proc/self/status"]  # no shell: dash clears its mask
    got = {}

    def ask():
        got["plain"] = subprocess.run(look, capture_output=True, text=True)
        got["ours"] = subprocess.run(process_tree.unblocked(look), capture_output=True, text=True)

    thread, before = threading.Thread(target=ask), signal.pthread_sigmask(signal.SIG_BLOCK, [])
    process_tree.quiet_start(thread)
    thread.join()
    assert signal.pthread_sigmask(signal.SIG_BLOCK, []) == before, "the starter has its own mask back"
    main = subprocess.run(look, capture_output=True, text=True)
    assert got["ours"].stdout == main.stdout and got["ours"].returncode == 0
    assert got["plain"].stdout != main.stdout, "the control: the block is inherited"


@pytest.mark.parametrize("start", [process_tree.quiet_start, _io._quiet_start])
def test_a_start_that_fails_gives_the_mask_back(start):
    def refused():
        raise RuntimeError("can't start new thread")

    before = signal.pthread_sigmask(signal.SIG_BLOCK, [])
    with pytest.raises(RuntimeError):
        start(types.SimpleNamespace(start=refused))
    assert signal.pthread_sigmask(signal.SIG_BLOCK, []) == before


def test_every_thread_a_capture_can_start_is_started_so():
    """`bga view`'s, the lab's and the developer tools' own are no capture's."""
    plain, made, quiet = [], collections.Counter(), collections.Counter()
    for path in sorted((capture_cells.REPO / "tools").rglob("*.py")):
        if path.name.startswith("dev_") or path.name in ("bga_view.py", "lab.py"):
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call):
                said = ast.unparse(node.func)
                name = said.rpartition(".")[2]
                made[path.name] += name in ("Thread", "Timer", "ThreadPoolExecutor")
                quiet[path.name] += name.endswith("quiet_start")
                if name == "start" and "thread" in said.lower():
                    plain.append(f"{path.name}: {said}")
    assert made == quiet, "a thread is made that no `quiet_start` starts"
    assert made.total() >= 9 and plain == ["process_tree.py: thread.start", "_io.py: thread.start"][::-1], (made, plain)
