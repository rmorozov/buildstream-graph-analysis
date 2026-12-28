"""UX-2530: `--inhibit` holds the sleep lock beside the build, never around it: the signal, the exit status and a refused
lock all reach what they are for. The fakes do as gnome-session-inhibit 46.0: the command in a process group of its own,
0 for one that a signal killed, 1 and no command when the session refuses."""

import json
import os
import pathlib
import signal
import sys

import pytest

from tests.capture_cells import Cell, until

INT = signal.SIGINT
FAKE = r"""#!{python}
import os, signal, sys, time
name, mark = os.path.basename(sys.argv[0]), os.environ["CELL_MARK"]
how = os.environ.get("CELL_" + name.split("-")[0].upper(), "holds")
at = next(n for n, word in enumerate(sys.argv) if n and not word.startswith("--") and word != "idle")
def say(what):
    with open(mark + "." + name, "a") as handle:
        handle.write(f"{{time.time()}} {{what}}\n")
say("asked")
if how == "refuses":
    sys.exit(f"** ({{name}}:1): WARNING **: could not be reached")
if how == "hangs":
    signal.signal(15, signal.SIG_IGN)
    os.close(1), os.close(2)
    time.sleep(100)
child = os.fork()
if not child:
    os.setpgid(0, 0)
    os.execvp(sys.argv[at], sys.argv[at:])
say("held")
if how == "leaves":
    while not os.path.exists(mark):
        time.sleep(0.01)
    os.kill(child, 9)
status = os.waitpid(child, 0)[1]
say("let go")
sys.exit(0 if os.WIFSIGNALED(status) else os.WEXITSTATUS(status))
"""
GNOME, SYSTEMD = "gnome-session-inhibit", "systemd-inhibit"
SHORT_WAIT = "from tools import bst_run_wrapped\nbst_run_wrapped.LOCK_WAIT_S = 1.0"


def _cell(tmp_path, **kw) -> Cell:
    cell = Cell(tmp_path, extra=("--inhibit", *kw.pop("extra", ())), **kw)
    for name in (GNOME, SYSTEMD):
        path = cell.where / "bin" / name
        path.write_text(FAKE.format(python=sys.executable))
        path.chmod(0o755)
    return cell


def _rows(cell, name) -> dict:
    path = pathlib.Path(f"{cell.mark}.{name}")
    rows = [line.split(None, 1) for line in path.read_text().splitlines()] if path.exists() else []
    return {what: float(when) for when, what in rows}


@pytest.mark.parametrize("form", ["logged", "no log", "wrapper"])
def test_one_ctrl_c_stops_bst_and_waits_for_it(tmp_path, form):
    kw = {"log": form != "no log", "wrapper": "#!/bin/sh\nbst build core.bst\n" if form == "wrapper" else None}
    with _cell(tmp_path, **kw) as cell:
        cell.start()
        cell.built()
        cell.kill(INT)
        assert cell.wait() == 128 + INT
        assert cell.ended() == "stopped" and cell.left() == {}
        if form != "wrapper":
            assert cell.bst_ended_before_the_pool()
        if form != "no log":
            assert "Pipeline Summary" in cell.log.read_text()
        for name in (GNOME, SYSTEMD):
            rows = _rows(cell, name)
            assert rows["held"] < float(cell.end_row()[0]) < rows["let go"], (name, rows)


@pytest.mark.parametrize("refused, held", [(GNOME, SYSTEMD), (SYSTEMD, GNOME)])
def test_a_refused_lock_costs_that_lock_and_not_the_build(tmp_path, refused, held):
    how = {f"CELL_{refused.split('-')[0].upper()}": "refuses"}
    with _cell(tmp_path, CELL_SECONDS="0.1", **how) as cell:
        cell.start()
        assert cell.wait() == 0, cell.said()
        assert cell.ended() == "completed" and "held" in _rows(cell, held)
        log = cell.log.read_text()
        assert f"{refused} holds no sleep lock (** ({refused}:1): WARNING **: could not be reached). Running" in log
        assert f"Inhibiting sleep for this build: {held}" in log
        assert log.index("Executing command") < log.index("holds no sleep lock") < log.index("bga-clocks start")


def test_an_inhibitor_that_never_answers_delays_the_build_by_its_deadline_alone(tmp_path):
    with _cell(tmp_path, patch=SHORT_WAIT, CELL_SECONDS="0.1", CELL_GNOME="hangs") as cell:
        cell.start()
        assert cell.wait() == 0
        assert "gnome-session-inhibit holds no sleep lock (no answer in 1s). Running anyway." in cell.log.read_text()
        assert cell.ended() == "completed" and cell.left() == {}


def test_two_that_never_answer_share_the_deadline(tmp_path):
    patch = SHORT_WAIT.replace("1.0", "3.0")
    with _cell(tmp_path, patch=patch, CELL_SECONDS="0.1", CELL_GNOME="hangs", CELL_SYSTEMD="hangs") as cell:
        cell.start()
        assert cell.wait() == 0
        rows = [line for line in cell.log.read_text().splitlines() if "no answer in 3s" in line]
        assert len(rows) == 2
        asked = max(_rows(cell, name)["asked"] for name in (GNOME, SYSTEMD))
        assert pathlib.Path(f"{cell.mark}.core.bst").stat().st_mtime - asked < 5.5


def test_the_wait_for_a_lock_is_not_the_builds_time(tmp_path):
    patch = SHORT_WAIT.replace("1.0", "4.0")
    with _cell(tmp_path, drive="snapshot", patch=patch, CELL_SECONDS="0.1", CELL_GNOME="hangs") as cell:
        cell.start()
        cell.wait()
        [run] = (cell.project / ".bga" / "runs").glob("*")
        assert json.loads((run / "tail.json").read_text())["build_wall_us"] < 4e6
        samples = [json.loads(line) for line in (run / "host-samples.jsonl").read_text().splitlines()]
        assert _rows(cell, GNOME)["asked"] and len(samples) < 5, samples


def test_ctrl_c_while_the_lock_is_asked_for_starts_no_build(tmp_path):
    patch = SHORT_WAIT.replace("1.0", "1000.0")
    with _cell(tmp_path, patch=patch, CELL_GNOME="hangs") as cell:
        cell.log.write_text("[00:00:00] an earlier build's\n")
        cell.start()
        until(lambda: _rows(cell, GNOME))
        cell.kill(INT)
        assert cell.wait() == 128 + INT
        assert not cell.mark.exists() and cell.left() == {} and "Traceback" not in cell.said()
        assert cell.log.read_text() == "[00:00:00] an earlier build's\n" and not cell.out.exists(), (
            "neither read nor lost"
        )


@pytest.mark.parametrize("flag", ["--cpu-samples", "--host-samples"])
def test_ctrl_c_in_that_wait_reads_no_earlier_builds_samples(tmp_path, flag):
    """UX-2633: the wait stands before the samplers start. UX-2802: with no build there is no report, and the file stays."""
    old = tmp_path / "old.jsonl"
    old.write_text("".join(json.dumps({"pid": 7, "element": "old.bst", "t": n, "cpu_us": n}) + "\n" for n in range(3)))
    patch = SHORT_WAIT.replace("1.0", "1000.0")
    with _cell(tmp_path, patch=patch, extra=(flag, str(old)), CELL_GNOME="hangs") as cell:
        cell.start()
        until(lambda: _rows(cell, GNOME))
        cell.kill(INT)
        assert cell.wait() == 128 + INT and not cell.mark.exists()
        assert old.read_text().count("old.bst") == 3 and not cell.out.exists()


def test_a_log_that_cannot_be_opened_is_refused_before_any_lock(tmp_path):
    with _cell(tmp_path) as cell:
        cell.argv[cell.argv.index("--wrapped-log") + 1] = f"{cell.where}/none/log"
        cell.start()
        assert cell.wait() and not cell.mark.exists() and not _rows(cell, GNOME)


def test_a_lock_lost_during_the_build_is_told_and_changes_no_status(tmp_path):
    with _cell(tmp_path, CELL_SECONDS="1", CELL_GNOME="leaves") as cell:
        cell.start()
        assert cell.wait() == 0
        assert "gnome-session-inhibit ended before the build did: the machine may have slept" in cell.said()
        assert "systemd-inhibit ended" not in cell.said()


def test_the_kill_step_takes_the_build_and_not_its_lock(tmp_path):
    with _cell(tmp_path, mode="stubborn", patch=SHORT_WAIT.replace("LOCK_WAIT_S", "TERM_WAIT_S")) as cell:
        cell.start()
        cell.built()
        cell.kill(INT, INT, INT, gap=0.5)  # the build's end is asked for, then forced
        assert cell.wait() == 128 + INT and cell.left() == {}
        assert "ended before the build did" not in cell.said() and "-inhibit (" not in cell.said(), cell.said()
        assert all("let go" in _rows(cell, name) for name in (GNOME, SYSTEMD))


def test_a_killed_bst_keeps_its_status(tmp_path):
    """The real inhibitor exits 0 over it."""
    with _cell(tmp_path) as cell:
        cell.start()
        cell.built()
        os.kill(int(until(pathlib.Path(f"{cell.mark}.core.bst").read_text)), signal.SIGKILL)
        assert cell.wait() != 0
        assert "Return code: -9" in cell.log.read_text()


def test_the_lock_goes_with_a_killed_bga(tmp_path):
    with _cell(tmp_path) as cell:
        cell.start()
        cell.built()
        cell.kill(signal.SIGKILL)
        cell.wait()
        until(lambda: all("let go" in _rows(cell, name) for name in (GNOME, SYSTEMD)))
