"""UX-2730: an exit whose ledger read fails leaves a close pending; the first good read closes only the holds whose
acquire row was in the ledger at that exit, never one the element's next sandbox took. Real `Broker`, FIFOs and files."""

import json
import os
import subprocess
import sys

import pytest

from tools.jobserver import _io, _jsonl
from tools.jobserver import audit as audit_mod
from tools.jobserver import broker as broker_mod

POOL = 3


class Rig:
    """One element under a plan's broker, its sandboxes' shims this process, its ledger unread while `out`."""

    def __init__(self, tmp_path, monkeypatch, untagged):
        _path, self.vault, _ = _io.open_jobserver(POOL + 1, str(tmp_path))
        self.px, self.ledger, self.decisions = tmp_path / "px", tmp_path / "ledger.jsonl", tmp_path / "decisions.jsonl"
        self.proxy = _io.create_jobserver_proxies(str(self.px), {"a.bst": "make"})["a.bst"]
        self.ledger.touch()
        self.decisions.touch()
        scratch = {"decisions": str(self.decisions), "proxies_dir": str(self.px)}
        self.broker = broker_mod.Broker(self.vault, {"a.bst": self.proxy}, {"a.bst": 1.0}, str(self.ledger), scratch)
        st = os.fstat(self.proxy)
        self.tag = {"element": "" if untagged else "a.bst", "fifo": f"{st.st_dev}:{st.st_ino}"}
        self.runs, self.out, self.kids = 0, False, []
        real = audit_mod.regular_file

        def opened(path, flags):
            if self.out and str(path) == str(self.ledger):
                raise OSError(5, "EIO")
            return real(path, flags)

        monkeypatch.setattr(audit_mod, "regular_file", opened)

    def start(self):
        self.runs += 1
        shim = {"element": "a.bst", "decision": "jobserver", "max_jobs": 4, "pid": os.getpid()}
        shim |= {"start": audit_mod._start_time(os.getpid()), "nonce": f"{self.runs:016d}"}
        with open(self.decisions, "a") as out:
            out.write(json.dumps(shim) + "\n")
        self.broker.poll()

    def exit(self):
        (self.px / f"a.bst.{self.runs:016d}.done").touch()
        self.broker.poll()

    def row(self, holder, event, tokens=1):
        row = {"event": event, "tokens": tokens, "t": 1.0, "tool": "make", "pid": holder.pid, "inv": str(holder.pid)}
        with open(self.ledger, "a") as out:
            out.write(json.dumps(row | self.tag | {"pidns": os.readlink("/proc/self/ns/pid")}) + "\n")

    def take(self):
        self.kids.append(subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE))
        assert len(os.read(self.proxy, 1)) == 1
        self.row(self.kids[-1], "acquire")
        return self.kids[-1]

    def kill(self, holder):
        holder.kill()
        holder.wait()

    def closed(self):
        return [row for row in _jsonl.iter_jsonl_rows(str(self.ledger)) if row["event"] == "closed"]

    def free(self):
        return _io._readable_tokens(self.vault) + _io._readable_tokens(self.proxy)


@pytest.fixture(params=[False, True], ids=["tagged", "untagged"])
def rig(tmp_path, monkeypatch, request):
    rig = Rig(tmp_path, monkeypatch, request.param)
    yield rig
    for kid in rig.kids:
        rig.kill(kid)
        kid.stdin.close()


def _outage_into_the_next_sandbox(rig):
    """Sandbox 1 exits under the outage; it ends once sandbox 2's client has a token and its row."""
    rig.start()
    rig.out = True
    rig.exit()
    rig.start()
    holder = rig.take()
    rig.out = False
    rig.broker.poll()
    return holder


def test_the_next_sandboxs_live_hold_outlasts_the_pending_close(rig):
    holder = _outage_into_the_next_sandbox(rig)
    assert (rig.closed(), rig.free(), rig.broker._unclosed) == ([], POOL - 1, {})
    rig.exit()
    rig.row(holder, "release")
    os.write(rig.proxy, b"+")
    for _ in range(3):
        rig.broker.poll()
    rig.broker.stop()
    assert (rig.free(), rig.broker.surplus, rig.broker.debt) == (POOL, 0, {})


def test_the_next_sandboxs_dead_holder_is_refunded(rig):
    """At once by its tag; a row with none waits for the exit (UX-1832)."""
    rig.kill(_outage_into_the_next_sandbox(rig))
    if not rig.tag["element"]:
        rig.exit()
    for _ in range(3):
        rig.broker.tick()
    assert (rig.free(), rig.broker.surplus) == (POOL, 0), "its token was closed as paid by an earlier exit"


def test_a_hold_from_before_the_exit_is_closed_by_the_first_good_read(rig):
    """The disk refused its release row and its byte came home: open, the audit would pay the token again."""
    rig.start()
    holder = rig.take()
    os.write(rig.proxy, b"+")
    rig.out = True
    rig.exit()
    rig.start()
    rig.take()
    rig.out = False
    rig.broker.poll()
    assert len(rig.closed()) == 1 and rig.closed()[0]["pid"] == holder.pid, rig.closed()
    rig.kill(holder)
    rig.broker.tick()
    assert rig.free() == POOL - 1


@pytest.mark.parametrize("glued", [False, True], ids=["newline", "glued"])
def test_a_hold_whose_newline_landed_after_the_exit_is_the_exits(rig, monkeypatch, glued):
    """Codex on #474: down through its `}` at the exit; the next writer's newline, or its row, ends the line later."""
    rig.start()
    holder = rig.take()
    os.write(rig.proxy, b"+")
    os.truncate(rig.ledger, rig.ledger.stat().st_size - 1)
    rig.out = True
    monkeypatch.setattr(rig.broker, "_log", lambda _row: False)  # refused too: no row of its own ends the line first
    rig.exit()
    if not glued:
        with open(rig.ledger, "a") as out:
            out.write("\n")
    rig.start()
    rig.take()
    rig.out = False
    monkeypatch.undo()
    rig.broker.poll()
    assert [row["pid"] for row in rig.closed()] == [holder.pid], rig.closed()
    rig.kill(holder)
    rig.broker.tick()
    assert rig.free() == POOL - 1


def test_an_unsized_ledgers_rows_already_read_are_the_exits(rig, monkeypatch):
    """The breaker's `mark.py`: the size cannot be read, but the tail had read the hold: open, it would be paid again."""
    rig.start()
    holder = rig.take()
    rig.broker.poll()
    os.write(rig.proxy, b"+")
    rig.kill(holder)
    rig.out = True
    with monkeypatch.context() as patch:
        _unsized(rig, patch)
        rig.exit()
    rig.start()
    rig.take()
    rig.out = False
    rig.broker.poll()
    assert ([row["pid"] for row in rig.closed()], rig.free()) == ([holder.pid], POOL - 1)


def _unsized(rig, patch):
    real = os.stat

    def stat(path, *args, **kwargs):
        if str(path) == str(rig.ledger):
            raise OSError(5, "EIO")
        return real(path, *args, **kwargs)

    patch.setattr(os, "stat", stat)


@pytest.mark.parametrize("why", ["unsized", "cut"])
def test_an_exit_whose_ledger_size_says_nothing_closes_no_hold(rig, monkeypatch, why):
    """The size cannot be read, or the ledger was cut since: sandbox 2's hold is not the exit's."""
    rig.start()
    if why == "cut":  # rows enough that the cut file's first ones end inside the size kept
        for _ in range(5):
            rig.row(rig.kids[0] if rig.kids else rig.take(), "release", 0)
        os.write(rig.proxy, b"+")
        rig.broker.poll()
    rig.out = True
    with monkeypatch.context() as patch:
        if why == "unsized":
            _unsized(rig, patch)
        rig.exit()
    if why == "cut":
        os.truncate(rig.ledger, 0)
    rig.start()
    rig.take()
    rig.out = False
    rig.broker.poll()
    assert (rig.closed(), rig.free()) == ([], POOL - 1)
