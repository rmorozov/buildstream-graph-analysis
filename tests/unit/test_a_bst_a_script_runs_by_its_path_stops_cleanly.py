"""UX-3231, UX-3232: the `bst` a script runs by its path, past bga's shim: it is told once, and leaves nothing behind."""

import os
import signal
import sys
import threading
import time
import types

import pytest

from tests.capture_cells import Cell, tagged
from tools import bst_run_wrapped, capture_owner, process_tree

INT, TERM, HUP = signal.SIGINT, signal.SIGTERM, signal.SIGHUP
BST = "../bin/bst build core.bst"
#: The script goes on waiting whatever its own signal did.
WAITS = "while kill -0 $p 2>/dev/null; do wait $p; done\n"


def _script(body: str) -> str:
    return f"#!/bin/bash\n{body}"


def _named_bst(body: str) -> str:
    """The step that writes a shell wrapper of that name."""
    return f"mkdir w; cat > w/bst <<'E'\n#!/bin/sh\n{body}\nE\nchmod +x w/bst\n"


#: The fake `bst` counts its SIGINTs, and may block the signal from its first on, as BuildStream does; one more then pends.
TOLD = """def told(*_):
    stop.append(open(mark + ".int", "a").write("x"))
    if env("CELL_BLOCKS"):
        signal.pthread_sigmask(signal.SIG_BLOCK, [2])
name ="""


def _counts(cell) -> None:
    fake = cell.where / "bin" / "bst"
    text = fake.read_text()
    for old, new in (
        ("name =", TOLD),
        ("signal.signal(2, lambda *_: stop.append(1))\nif", "signal.signal(2, told)\nif"),
        ("server.kill()", 'if 2 in signal.sigpending():\n    open(mark + ".int", "a").write("p")\nserver.kill()'),
    ):
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    fake.write_text(text)


def _pumped(cell) -> tuple:
    """The capture on a terminal of its own that a reader empties, and the terminal's master."""
    master = cell.on_terminal()

    def pump():
        try:
            while os.read(master, 65536):
                pass
        except OSError:
            pass

    threading.Thread(target=pump, daemon=True).start()
    return cell, master


APART = {
    "timeout": f"timeout 600 {BST}\n",
    "job control": f"trap : INT\nset -m\n{BST} & p=$!\n{WAITS}",
    "its wrapper": _named_bst('../bin/bst "$@"; exit $?') + "timeout 600 ./w/bst build core.bst\n",
    "the shell dies": f"set -m\n{BST} & p=$!\nwait $p\n",
}
FORWARDS = {
    "at once": f"set -m\n{BST} & p=$!\ntrap 'kill -INT $p' INT\n{WAITS}",
    "late": f"set -m\n{BST} & p=$!\ntrap 'sleep 0.3; kill -INT $p' INT\n{WAITS}",
    "its group": f"set -m\n{BST} & p=$!\ntrap 'kill -INT -- -$p' INT\n{WAITS}",
}


@pytest.mark.parametrize("script", APART.values(), ids=APART)
def test_one_in_a_group_of_its_own_hears_one_sigint(tmp_path, script):
    with Cell(tmp_path, wrapper=_script(script), BGA_INTERRUPT_GRACE_SECONDS="30") as cell:
        _counts(cell)
        with open(cell.where / "shown", "w") as shown:
            cell.start(stdout=shown)
        cell.built()
        began = time.monotonic()
        cell.kill(INT)
        assert cell.wait() == 130 and cell.ended() == "stopped", cell.said()
        assert time.monotonic() - began < 15, "the grace was waited out"
        assert (cell.where / "mark.int").read_text() == "x" and "Pipeline Summary" in (cell.where / "shown").read_text()
        assert cell.left() == {}


@pytest.mark.parametrize("script", FORWARDS.values(), ids=FORWARDS)
def test_one_its_script_tells_is_not_told_twice(tmp_path, script):
    """It is still stopping when its turn comes: only its own mask says that it was told."""
    env = {"CELL_BLOCKS": "1", "CELL_STOP_S": "2.5", "BGA_INTERRUPT_GRACE_SECONDS": "30"}
    with Cell(tmp_path, wrapper=_script(script), **env) as cell:
        _counts(cell)
        cell.start()
        cell.built()
        cell.kill(INT)
        assert cell.wait() == 130 and cell.ended() == "stopped", cell.said()
        assert (cell.where / "mark.int").read_text() == "x"


@pytest.mark.parametrize(
    "job, answered", [("", False), ("1", False), ("1", True)], ids=["fetches", "builds", "answered"]
)
def test_one_its_script_told_that_asks_is_not_told_for_an_answer(tmp_path, job, answered):
    """Who pressed Ctrl-C is still there: a second SIGINT would end the build in their place, or ask again."""
    env = {"CELL_JOB": job, "CELL_SECONDS": "5", "BGA_INTERRUPT_GRACE_SECONDS": "30"}
    with Cell(tmp_path, mode="asks", wrapper=_script(FORWARDS["at once"]), **env) as cell:
        _, master = _pumped(cell)
        cell.built()
        cell.kill(INT)
        if answered:  # its jobs go on
            time.sleep(0.8)
            (job,) = [pid for pid, line in tagged(cell.tag).items() if line.startswith("sleep 120")]
            assert process_tree.state(process_tree.identity(job)) == "T"
            os.kill(job, signal.SIGCONT)
        assert cell.wait() == 130 and cell.ended() == "completed"
        os.close(master)


#: As BuildStream does for a moment while it starts, longer.
HOLDS = """open(mark, "w").close()
signal.pthread_sigmask(signal.SIG_BLOCK, [2])
time.sleep(2.5)
signal.pthread_sigmask(signal.SIG_UNBLOCK, [2])
"""


def test_one_that_blocks_the_signal_as_it_starts_is_told_after(tmp_path):
    """No script told it: that one keeps SIGINT blocked."""
    with Cell(tmp_path, wrapper=_script(APART["timeout"]), BGA_INTERRUPT_GRACE_SECONDS="30") as cell:
        _counts(cell)
        fake = cell.where / "bin" / "bst"
        old = 'open(mark, "w").close()\nwhile'
        assert fake.read_text().count(old) == 1
        fake.write_text(fake.read_text().replace(old, HOLDS + "while"))
        cell.start()
        cell.built()
        began = time.monotonic()
        cell.kill(INT)
        assert cell.wait() == 130 and cell.ended() == "stopped", cell.said()
        assert time.monotonic() - began < 15 and (cell.where / "mark.int").read_text() == "x"


@pytest.mark.parametrize("script", [f"{BST}\n", APART["timeout"]], ids=["its group", "another"])
@pytest.mark.parametrize("signals", [(TERM,), (HUP,), (INT,), (INT, INT)], ids=["term", "hup", "int", "int twice"])
def test_one_on_a_terminal_leaves_no_job_stopped(tmp_path, script, signals):
    """Nobody answers its question: the jobs it stopped for it are ended. Where nobody can, bga's second SIGINT does."""
    env = {"CELL_JOB": "1", "CELL_SECONDS": "50", "BGA_INTERRUPT_GRACE_SECONDS": "4" if INT in signals else "30"}
    with Cell(tmp_path, mode="asks", wrapper=_script(script), **env) as cell:
        _, master = _pumped(cell)
        cell.built()
        began = time.monotonic()
        cell.kill(*signals, gap=1.3)
        assert cell.wait() == 128 + signals[0]
        assert cell.left() == {}
        asked = signals[0] == INT and "timeout" not in script
        assert cell.ended() == ("" if asked else "stopped"), "who pressed Ctrl-C is asked, and nobody else"
        assert signals[0] == INT or time.monotonic() - began < 20
        os.close(master)


def test_a_service_the_script_started_is_no_job_of_the_build(tmp_path):
    script = _script(f"setsid sleep 77 &\n{BST}\n")
    env = {"CELL_JOB": "1", "CELL_SECONDS": "50", "BGA_INTERRUPT_GRACE_SECONDS": "3"}
    with Cell(tmp_path, mode="asks", wrapper=script, **env) as cell:
        _, master = _pumped(cell)
        cell.built()
        cell.kill(INT)
        assert cell.wait() == 130
        assert list(cell.left().values()) == ["sleep 77 "]
        os.close(master)


@pytest.mark.parametrize("step", ['exec ../bin/bst "$@"', '../bin/bst "$@"; exit $?', 'exec bst "$@"'], ids=str)
@pytest.mark.parametrize("asks", [False, True], ids=["pipe", "terminal"])
def test_a_service_a_wrapper_named_bst_started_is_spared(tmp_path, step, asks):
    """A stopped one is a job: this one runs. The capture's wait after a SIGTERM may be over before its shim's own is."""
    script = _named_bst(f"setsid sleep 77 >/dev/null 2>&1 &\n{step}")
    env = {"CELL_JOB": "1", "CELL_SECONDS": "50", "BGA_INTERRUPT_GRACE_SECONDS": "3"}
    mode = "asks" if asks else "graceful"
    early = "from tools import bst_run_wrapped\nbst_run_wrapped.TERM_WAIT_S -= 1"
    with Cell(tmp_path, mode=mode, patch=early, wrapper=_script(script + "./w/bst build core.bst\n"), **env) as cell:
        master = _pumped(cell)[1] if asks else cell.start() and None
        cell.built()
        cell.kill(INT)
        assert cell.wait() == 130
        assert list(cell.left().values()) == ["sleep 77 "]
        if asks:
            os.close(master)


NEXT = {"by its path": f"{BST}\n", "under timeout": f"timeout 600 {BST}\n", "bga's shim": "bst show core.bst\n" * 4}


@pytest.mark.parametrize("sig", [TERM, HUP])
@pytest.mark.parametrize("step", NEXT.values(), ids=NEXT)
def test_the_steps_a_script_still_has_run_on_a_terminal_too(tmp_path, step, sig):
    script = _script(f"trap 'echo stopping' INT\n: > $CELL_MARK.step\nsleep 1.5\n{step}: > $CELL_MARK.cleanup\n")
    with Cell(tmp_path, wrapper=script, CELL_SECONDS="2") as cell:
        _, master = _pumped(cell)
        cell.built(".step")
        cell.kill(sig)
        assert cell.wait() == 128 + sig
        assert (cell.where / "mark.cleanup").exists(), "a step of the script was cut"
        assert cell.ended() == ("" if "show" in step else "completed")
        os.close(master)


def test_a_shell_of_its_name_asks_nothing_and_goes_on(tmp_path):
    script = _script(
        _named_bst(f'{BST.split()[0]} --no-interactive "$@"\n: > $CELL_MARK.cleanup') + "./w/bst build core.bst\n"
    )
    with Cell(tmp_path, wrapper=script.replace("#!/bin/sh", "#!/bin/bash"), CELL_SECONDS="50") as cell:
        _, master = _pumped(cell)
        cell.built()
        cell.kill(TERM)
        assert cell.wait() == 143 and cell.ended() == "stopped"
        assert (cell.where / "mark.cleanup").exists()
        os.close(master)


def test_a_stopped_one_is_not_waited_for(tmp_path):
    """It hears nothing: the sweep continues it, and the kernel only one that has a group of its own."""
    script = _script(
        f"{BST} & p=$!\nuntil [ -e $CELL_MARK ]; do sleep 0.1; done\nkill -STOP $p\n: > $CELL_MARK.step\nsleep 50\n"
    )
    with Cell(tmp_path, wrapper=script, BGA_INTERRUPT_GRACE_SECONDS="30") as cell:
        cell.start()
        cell.built(".step")
        began = time.monotonic()
        cell.kill(INT)
        assert cell.wait() == 130 and time.monotonic() - began < 15 and cell.left() == {}


def test_the_script_goes_on_after_the_one_that_would_ask(tmp_path):
    """After a recorded build too: whether one asks is read off itself."""
    script = _script(f"trap 'echo stopping' INT\nCELL_SECONDS=0 bst build other.bst\n{BST}\n: > $CELL_MARK.cleanup\n")
    env = {"CELL_JOB": "1", "CELL_SECONDS": "50", "BGA_INTERRUPT_GRACE_SECONDS": "30"}
    with Cell(tmp_path, mode="asks", wrapper=script, **env) as cell:
        _, master = _pumped(cell)
        cell.built(".core.bst")
        began = time.monotonic()
        cell.kill(TERM)
        assert cell.wait() == 143 and cell.ended() == "stopped" and time.monotonic() - began < 15
        assert (cell.where / "mark.cleanup").exists() and cell.left() == {}
        os.close(master)


@pytest.mark.parametrize("sig, terminal", [(INT, False), (TERM, True)], ids=["ctrl-c", "would ask"])
def test_one_whose_shell_dies_has_the_grace(tmp_path, sig, terminal):
    """`bst build & wait` in the script's group: the sweep would leave it 2 s."""
    env = {"CELL_JOB": "1", "CELL_STOP_S": "4", "BGA_INTERRUPT_GRACE_SECONDS": "30"}
    mode = "asks" if terminal else "graceful"
    with Cell(tmp_path, mode=mode, wrapper=_script(f"exec 3<&0\n{BST} <&3 &\nwait\n"), **env) as cell:
        master = _pumped(cell)[1] if terminal else cell.start() and None
        cell.built()
        cell.kill(sig)
        assert cell.wait() == 128 + sig and cell.ended() == "stopped", cell.said()
        if terminal:
            os.close(master)


WRAPPER = """import os, signal, subprocess, sys
heard = []
signal.signal(2, lambda *_: heard.append(1))
subprocess.call(["../bin/bst", *sys.argv[1:]])
open(os.environ["CELL_MARK"] + ".wrapper", "w").write("x" * len(heard))
"""


@pytest.mark.parametrize("under, heard", [("", "x"), ("timeout 600 ", "")], ids=["its group", "another"])
@pytest.mark.parametrize("sig", [INT, TERM], ids=["ctrl-c", "would ask"])
def test_a_wrapper_of_its_name_is_not_told_beside_the_group(tmp_path, under, heard, sig):
    """In a group of its own it hears nothing, as on main: the `bst` below it is told."""
    script = _script(
        f"mkdir w; cat > w/bst <<'E'\n#!{sys.executable}\n{WRAPPER}E\nchmod +x w/bst\n{under}./w/bst build core.bst\n"
    )
    with Cell(tmp_path, mode="asks" if sig == TERM else "graceful", wrapper=script, CELL_JOB="1") as cell:
        master = _pumped(cell)[1] if sig == TERM else cell.start() and None
        cell.built()
        cell.kill(sig)
        assert cell.wait() == 128 + sig and cell.ended() == "stopped", cell.said()
        assert (cell.where / "mark.wrapper").read_text() == heard
        if sig == TERM:
            os.close(master)


CLEANS = """import os, subprocess, sys, time
step = subprocess.Popen(["../bin/bst", *sys.argv[1:]])
try:
    step.wait()
except KeyboardInterrupt:
    step.wait()
    time.sleep(2.5)
    open(os.environ["CELL_MARK"] + ".cleanup", "w").close()
"""


def test_a_wrapper_of_its_name_cleans_up_after_its_bst(tmp_path):
    """Its script told both; with its `bst` gone it is no build that heard nothing."""
    script = _script(
        f"mkdir w; cat > w/bst <<'E'\n#!{sys.executable}\n{CLEANS}E\nchmod +x w/bst\n"
        f"set -m\n./w/bst build core.bst & p=$!\ntrap 'kill -INT -- -$p' INT\n{WAITS}"
    )
    with Cell(tmp_path, wrapper=script, BGA_INTERRUPT_GRACE_SECONDS="30") as cell:
        cell.start()
        cell.built()
        cell.kill(INT)
        assert cell.wait() == 130 and cell.ended() == "stopped", cell.said()
        assert (cell.where / "mark.cleanup").exists()


@pytest.mark.parametrize(
    "line, seconds, ends",
    [("trap : INT\ntimeout 600 ./w/bst artifact checkout x", 2.5, 1), ("./w/bst build x & wait", 25, 0)],
    ids=["a checkout", "deaf for good"],
)
def test_what_is_no_build_that_heard_is_left_as_it_is(tmp_path, line, seconds, ends):
    """A step in a group of its own ends by itself; one that never hears is not waited for."""
    body = f"import os, time\nopen(os.environ['CELL_MARK'], 'w').close()\ntime.sleep({seconds})\n"
    script = _script(
        f"mkdir w; cat > w/bst <<'E'\n#!{sys.executable}\n{body}E\nchmod +x w/bst\n{line}\necho $? > $CELL_MARK.rc\n"
    )
    with Cell(tmp_path, wrapper=script, BGA_INTERRUPT_GRACE_SECONDS="30") as cell:
        cell.start()
        cell.built()
        began = time.monotonic()
        cell.kill(INT)
        assert cell.wait() == 130 and time.monotonic() - began < 15 and cell.left() == {}
        assert not ends or (cell.where / "mark.rc").read_text() == "0\n"


@pytest.mark.parametrize(
    "came, stage, blocked, looks",
    [
        (TERM, INT, False, [0, 1, 0]),  # one look is a `bst` that answers itself, its stdin at its end
        (HUP, INT, False, [0, 1, 0]),
        (INT, INT, False, [0, 0, 0]),
        (TERM, TERM, False, [0, 0, 0]),
        (TERM, INT, True, [0, 0, 0]),
    ],
)
def test_the_one_that_stopped_its_jobs_is_told_once_more(monkeypatch, came, stage, blocked, looks):
    sent: list = []
    rows = {
        pid: process_tree.Row(ppid, sid, state, 1, 7, "x")
        for pid, ppid, sid, state in [
            (10, 9, 10, "S"),
            (11, 10, 10, "S"),
            (12, 11, 10, "S"),
            (13, 12, 13, "T"),
            (15, 11, 15, "T"),
            (14, 13, 13, "S"),
            (16, 10, 10, "S"),  # another build, which asks nothing
            (17, 12, 10, "S"),  # a fork of that `bst`, on its way to be a job
        ]
    }
    monkeypatch.setattr(process_tree, "scan", lambda: rows)
    monkeypatch.setattr(
        process_tree, "runs", lambda pid, _name: pid in (11, 12, 16, 17)
    )  # a wrapper, its `bst`, and more
    monkeypatch.setattr(process_tree, "words", lambda pid: [b"bst", b"%d" % min(pid, 12)])
    monkeypatch.setattr(process_tree, "disposes", lambda _pid, _sig, how: blocked and how == "SigBlk")
    monkeypatch.setattr(process_tree, "send", lambda member, sig: sent.append((member, sig)))
    owner = capture_owner.Owner()
    owner.seen.append(came)
    stop = bst_run_wrapped._Stop(types.SimpleNamespace(pid=10, returncode=None), print, owner, list)
    stop.sig = stage
    for count in looks:
        sent.clear()
        stop.watched_at = -bst_run_wrapped.POLL_S
        stop.watch()
        assert sent == [((12, 7), INT)] * count
    assert owner.late == {(13, 7), (14, 7)}
