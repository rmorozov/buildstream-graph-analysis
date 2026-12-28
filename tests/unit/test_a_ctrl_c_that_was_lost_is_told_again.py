"""UX-3773: a step that lost the Ctrl-C hears it, a `bst` whose terminal is gone is stopped, and one that does nothing is
not waited for; none of the three meets a process that heard and works."""

import os
import shlex
import shutil
import signal
import subprocess
import sys
import time

import pytest

from tests.capture_cells import Cell, until
from tools import process_tree, stop_looks

INT, TERM, HUP = signal.SIGINT, signal.SIGTERM, signal.SIGHUP
BST = "../bin/bst build core.bst"
needs_dash = pytest.mark.skipif(not shutil.which("dash"), reason="no dash here")
QUICK = "from tools import stop_looks as s\ns.QUIET_S, s.QUIET_TICKS = 2, 10_000\n"  # the fake `bst` looks at its clock

SHIM = f"""
from tools import bst_run_wrapped
write_shim = bst_run_wrapped.write_bst_shim
def quick(where, *told):
    path = write_shim(where, *told)
    with open(path) as handle:
        text = handle.read().replace("sys.exit(shim_main(", {QUICK!r} + "sys.exit(shim_main(", 1)
    with open(path, "w") as handle:
        handle.write(text)
    return path
bst_run_wrapped.write_bst_shim = quick
"""

#: What a step is when the signal comes, by its shell. `$1` names the file that is there once it is so.
STEPS = {
    # as one between its fork and its program: a handler that is the shell's takes the signal
    "before its program": ("dash", "( trap 'exec sleep 60' INT; : > $1; while :; do :; done ); :", True),
    "bash loses none": ("bash", "( trap 'exec sleep 60' INT; : > $1; while :; do :; done ); :", False),
    "it waits for a program": ("dash", "( trap : INT; : > $1; sleep 60; exec sleep 60 ); :", False),
    "its cleanup comes later": (
        "dash",
        "( trap 'sleep 30; exec sleep 60' INT; : > $1; while :; do :; done ); :",
        False,
    ),
    "it runs its program": ("dash", ": > $1; exec sleep 60", False),
}


def _below(script) -> set:
    return process_tree.below(process_tree.scan(), script.pid)


@needs_dash
@pytest.mark.parametrize("step", STEPS)
def test_only_a_step_before_its_program_is_told_again(tmp_path, monkeypatch, step):
    shell, body, told = STEPS[step]
    script = subprocess.Popen([shell, "-c", f"trap : INT; {body}", shell, str(tmp_path / "up")], start_new_session=True)
    try:
        until((tmp_path / "up").exists)
        if step == "it waits for a program":
            until(lambda: [b"sleep", b"60"] in map(process_tree.words, _below(script)))
        monkeypatch.setattr(stop_looks, "EXEC_S", 30 if told else 0.1)
        monkeypatch.setattr(stop_looks, "SEND_S", 0)  # what is forked in the send is the next test's
        starting = stop_looks.Starting(script.pid)
        starting.sent(INT)
        lost = [until(lambda pid=pid: process_tree.words(pid))[0] for pid, _start in starting.lost()]
        assert lost == [b"sleep"] * told
    finally:
        os.killpg(script.pid, signal.SIGKILL)
        script.wait()


@needs_dash
@pytest.mark.parametrize(
    "when, told", [("the list", 1), ("after it", 1), ("the send", 1), ("a slow send", 0), ("it left the group", 0)]
)
def test_one_forked_during_the_stop_is_told_unless_it_may_have_heard(tmp_path, monkeypatch, when, told):
    body = "trap : INT; while [ ! -e $1 ]; do :; done; ( trap 'exec sleep 60' INT; : > $1.up; while :; do :; done ); :"
    script = subprocess.Popen(["dash", "-c", body, "dash", str(tmp_path / "go")], start_new_session=True)
    try:
        monkeypatch.setattr(stop_looks, "EXEC_S", 30 if told else 0.1)

        def begins():
            (tmp_path / "go").touch()
            until((tmp_path / "go.up").exists)

        listdir, killpg = os.listdir, os.killpg
        if when == "the list":
            monkeypatch.setattr(os, "listdir", lambda path: (listdir(path), begins())[0])
        starting = stop_looks.Starting(script.pid)
        monkeypatch.setattr(os, "listdir", listdir)
        assert len(starting.members) == (when == "the list")
        if when in ("the send", "a slow send"):
            monkeypatch.setattr(stop_looks, "SEND_S", 0 if when == "a slow send" else 99)
            monkeypatch.setattr(os, "killpg", lambda *to: (begins(), killpg(*to)))
        elif when != "the list":
            begins()
        starting.sent(INT)
        monkeypatch.setattr(os, "killpg", killpg)
        if when == "it left the group":
            starting.group = 1
        assert len(list(starting.lost())) == told
    finally:
        os.killpg(script.pid, signal.SIGKILL)
        script.wait()


#: A step forked in the send that runs its program before anyone looks: its shell, the program, and whether it is told.
CATCHES = "import os, signal, sys, time; signal.signal(2, print); open(sys.argv[1], 'w'); time.sleep(60)"
BEGAN = {
    "never heard": ("dash", ": > $1.ran; exec sleep 60", 1),
    "its flag is behind": ("dash", ": > $1.ran; exec sleep 60", 1),
    "its handlers are behind": ("dash", ": > $1.ran; exec sleep 60", 1),
    "it left the group": ("dash", ": > $1.ran; exec sleep 60", 0),
    "may have heard": ("dash", f'exec {sys.executable} -c "{CATCHES}" $1.ran', 0),
    "bash loses none": ("bash", ": > $1.ran; exec sleep 60", 0),
}


@needs_dash
@pytest.mark.parametrize("step", BEGAN)
def test_one_whose_program_began_before_the_look_is_told_if_it_never_heard(tmp_path, monkeypatch, step):
    shell, runs, told = BEGAN[step]
    body = f"trap : INT; while [ ! -e $1 ]; do :; done; ( trap '{runs}' INT; : > $1.up; while :; do :; done ); :"
    body = body.replace(f"'{runs}'", shlex.quote(runs))
    script = subprocess.Popen([shell, "-c", body, shell, str(tmp_path / "go")], start_new_session=True)
    killpg, looks = os.killpg, []

    def behind(name, late):
        """`name`'s first look at the step falls inside the kernel's exec."""
        real = getattr(stop_looks, name)

        def look(pid, *sig):
            looks.append(pid)
            return late(real(pid, *sig)) if looks.count(pid) == 1 else real(pid, *sig)

        monkeypatch.setattr(stop_looks, name, look)

    def slow(*to):
        (tmp_path / "go").touch()
        until((tmp_path / "go.up").exists)
        killpg(*to)
        until((tmp_path / "go.ran").exists)
        until(lambda: any(process_tree.words(pid)[1:2] in ([b"60"], [b"-c"]) for pid in _below(script)))
        if step == "its flag is behind":
            behind("_stat", lambda row: row and row._replace(flags=row.flags | stop_looks._FORKED))
        elif step == "its handlers are behind":
            behind("_never_heard", lambda _never: False)

    try:
        starting = stop_looks.Starting(script.pid)
        monkeypatch.setattr(stop_looks, "SEND_S", 99)
        monkeypatch.setattr(os, "killpg", slow)
        starting.sent(INT)
        monkeypatch.setattr(os, "killpg", killpg)
        if step == "it left the group":
            starting.group = 1
        assert len(list(starting.lost())) == told
    finally:
        killpg(script.pid, signal.SIGKILL)
        script.wait()


@needs_dash
def test_a_capture_ends_the_step_that_did_not_hear(tmp_path):
    script = (
        "#!/usr/bin/env dash\ntrap 'exit 3' INT\n( trap 'exec sleep 50' INT; : > $CELL_MARK; while :; do :; done )\n:\n"
    )
    slow = "from tools import stop_looks\nstop_looks.EXEC_S = 20\n"  # the machine may be
    with Cell(tmp_path, wrapper=script, before=slow, BGA_INTERRUPT_GRACE_SECONDS="50") as cell:
        cell.start()
        cell.built()
        began = time.monotonic()
        cell.kill(INT)
        assert cell.wait() == 128 + INT and time.monotonic() - began < 40, cell.said()
        assert "did not stop" not in cell.said() and cell.left() == {}
        assert "ended what the capture had left" not in cell.said()  # it heard, and was not only swept


#: Where the script's `bst` writes, on a terminal that goes, and after how long it is told to stop for that.
GONE = {
    "both outputs": (BST, 1),
    "under timeout": (f"timeout 100 {BST}", 2),
    "its input alone": (f"{BST} > $CELL_MARK.log 2>&1", 0),
    "one output": (f"{BST} 2> $CELL_MARK.log", 0),
    "it asks nothing": (BST.replace("build", "--no-interactive build"), 0),
}


@pytest.mark.parametrize("step", GONE)
def test_one_whose_terminal_is_gone_waits_for_no_answer(tmp_path, step):
    line, told = GONE[step]
    grace = "40" if told else "8"
    with Cell(tmp_path, mode="slow", wrapper=f"#!/bin/bash\n{line}\n", BGA_INTERRUPT_GRACE_SECONDS=grace) as cell:
        master = cell.on_terminal()
        cell.built()
        began = time.monotonic()
        os.close(master)  # the kernel's SIGHUP comes with it
        assert cell.wait() == 128 + HUP
        took = time.monotonic() - began
        assert told <= took < 30 if told else took >= 8, took
        assert cell.ended() == "stopped" and cell.left() == {}


def test_one_that_a_cleanup_runs_is_left_to_it(tmp_path):
    """Not told that its terminal is gone, nor that it is stuck."""
    push = "#!/bin/bash\nsleep 4.5\necho pushed > $CELL_MARK.push\n"
    script = f"#!/bin/bash\ntrap : HUP INT\n{BST}\n../more/bst build core.bst\n"
    with Cell(tmp_path, wrapper=script, before=QUICK, BGA_INTERRUPT_GRACE_SECONDS="20") as cell:
        (cell.where / "more").mkdir()
        (cell.where / "more" / "bst").write_text(push)
        (cell.where / "more" / "bst").chmod(0o755)
        master = cell.on_terminal()
        cell.built()
        os.close(master)
        assert cell.wait() == 128 + HUP and (cell.where / "mark.push").exists()


def _work(code: str, *more: str):
    proc = subprocess.Popen([sys.executable, "-c", f"import os, sys, time\n{code}\ntime.sleep(60)", *more], stdout=-1)
    assert proc.stdout.read(1) == b"."
    return proc


#: What a process does after it said it is up, and whether that is nothing.
WORKS = {
    "sleeps": ("os.write(1, b'.')", True),
    "computes": ("os.write(1, b'.')\nend = time.time() + 9\nwhile time.time() < end: pass", False),
    "computes in a thread": (
        "import threading\nthreading.Thread(target=lambda: [n * n for n in range(10**9)], daemon=True).start()\nos.write(1, b'.')",
        False,
    ),
    "writes now and then": (
        "os.write(1, b'.')\nwhile True: os.write(2, b''), os.write(1, b'x'), time.sleep(0.05)",
        False,
    ),
    "starts another": (
        "os.write(1, b'.')\nwhile True:\n os.fork() or (time.sleep(0.15), os._exit(0))\n time.sleep(0.1)",
        False,
    ),
    "is stopped": ("os.write(1, b'.')\nos.kill(os.getpid(), 19)", False),
}


#: The state that shows that it is so.
ENDS_IN = {"sleeps": "S", "is stopped": "T"}


@pytest.mark.parametrize("does", WORKS)
def test_only_one_that_does_nothing_is_stuck(monkeypatch, does):
    monkeypatch.setattr(stop_looks, "QUIET_S", 4)
    code, stuck = WORKS[does]
    proc, quiet = _work(code), stop_looks.Quiet()
    try:
        if does in ENDS_IN:
            until(lambda: (row := stop_looks._stat(proc.pid)) and row.state == ENDS_IN[does])
        found, spent = [], 0
        for _ in range(8):
            if does == "computes in a thread":  # however little of the machine it gets
                spent = until(lambda least=spent + 2: (now := stop_looks._stat(proc.pid).ticks) >= least and now)
            rows = process_tree.scan()
            found.append(quiet.look(process_tree.living(rows, process_tree.below(rows, proc.pid) | {proc.pid})))
            time.sleep(0.07)
        assert found == ([False] * 4 + [True] * 4 if stuck else [False] * 8)
    finally:
        proc.kill()
        proc.communicate()


@pytest.mark.parametrize(
    "wrapper", [None, f"#!/bin/bash\ntrap : INT\n{BST}\n", "#!/bin/bash\ntrap : INT\nbst build core.bst\n"]
)
def test_a_stuck_bst_loses_the_rest_of_its_grace(tmp_path, wrapper):
    """The direct one, one a script runs by its path, and one a shim runs, which judges its own."""
    env = {"BGA_INTERRUPT_GRACE_SECONDS": "40"}
    with Cell(tmp_path, mode="slow", wrapper=wrapper, before=QUICK, patch=SHIM, log=wrapper is None, **env) as cell:
        cell.start()
        cell.built()
        began = time.monotonic()
        cell.kill(INT)
        assert cell.wait() == 128 + INT
        took = time.monotonic() - began
        assert cell.ended() == "stopped" and cell.left() == {}
        assert took < 30 and "bst is stuck: " in cell.said(), (took, cell.said())


def test_one_that_may_ask_is_not_stuck(tmp_path):
    with Cell(tmp_path, mode="slow", before=QUICK, log=False, BGA_INTERRUPT_GRACE_SECONDS="6") as cell:
        master = cell.on_terminal()
        cell.built()
        began = time.monotonic()
        cell.kill(INT)
        assert cell.wait() == 128 + INT and time.monotonic() - began >= 5
        said = os.read(master, 65_536)
        os.close(master)
        assert b"is stuck" not in said and b"did not stop within 6s" in said


@pytest.mark.parametrize("flag, asks", [("build", True), ("--no-interactive", False)])
def test_only_a_bst_with_both_outputs_on_a_terminal_may_ask(flag, asks):
    master, slave = os.openpty()
    argv = [sys.executable, "-c", "import time; time.sleep(60)", flag]
    for err in (slave, subprocess.DEVNULL):
        proc = subprocess.Popen(argv, stdout=slave, stderr=err)
        try:
            until(lambda pid=proc.pid: flag.encode() in process_tree.words(pid))  # empty for a moment after the exec
            assert stop_looks.may_ask(proc.pid) is (asks and err == slave)
        finally:
            proc.kill()
            proc.wait()
    os.close(master)
    os.close(slave)


def test_a_look_that_fails_does_not_keep_the_signal(tmp_path):
    """No descriptor is free for it."""
    refused = "from tools import stop_looks\ndef none(group): raise OSError(24, 'Too many open files')\nstop_looks.Starting = none\n"
    with Cell(tmp_path, wrapper=f"#!/bin/bash\n{BST}\n", before=refused, BGA_INTERRUPT_GRACE_SECONDS="30") as cell:
        cell.start()
        cell.built()
        cell.kill(INT)
        assert cell.wait() == 128 + INT and cell.ended() == "stopped" and "Too many" not in cell.said()


@pytest.mark.parametrize("run", [BST.replace("../bin/", "../../bin/"), "./inner.sh"], ids=["its bst", "its script's"])
def test_a_capture_inside_one_sees_that_the_terminal_is_gone(tmp_path, run):
    """It is told with a SIGINT, as by a Ctrl-C."""
    with Cell(tmp_path, mode="slow", wrapper="", BGA_INTERRUPT_GRACE_SECONDS="40") as cell:
        inner = f"{sys.executable} {cell.where / 'driver.py'} run {cell.project} {cell.where / 'inner.json'} -- "
        (cell.project / "wrapper.sh").write_text(
            f"#!/bin/bash\n{inner}{run.replace('../../bin', str(cell.where / 'bin'))}\n"
        )
        (cell.project / "inner.sh").write_text(f"#!/bin/bash\n{cell.where / 'bin' / 'bst'} build core.bst\n")
        (cell.project / "inner.sh").chmod(0o755)
        master = cell.on_terminal()
        cell.built()
        began = time.monotonic()
        os.close(master)
        assert cell.wait() == 128 + HUP and time.monotonic() - began < 30
        assert cell.ended() == "stopped" and cell.left() == {}
