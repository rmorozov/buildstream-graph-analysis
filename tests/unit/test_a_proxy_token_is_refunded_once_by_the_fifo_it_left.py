"""UX-1835 on: a dead holder's token goes back once, to the pool its acquire row's `fifo` names - real FIFOs, real
killed holders, the broker driven directly."""

import json
import os
import subprocess
import time

import pytest

from tools.jobserver import _io
from tools.jobserver import audit as audit_mod
from tools.jobserver.broker import Broker


class _Rig:
    def __init__(self, tmp_path, elements=("e",), pool=4, mode="nodec"):
        self.mode, self.pool, self.procs, self.fds = mode, pool, [], []
        self.vault = self._fifo(tmp_path / "global")
        self.proxy = {name: self._fifo(tmp_path / f"proxy-{name}") for name in elements}
        os.write(self.vault, b"+" * pool)
        self.ledger, self.decisions = tmp_path / "ledger.jsonl", tmp_path / "decisions.jsonl"
        self.ledger.touch()
        self.decisions.touch()
        scratch = {"decisions": str(self.decisions)} if mode == "dec" else {}
        self.broker = Broker(self.vault, self.proxy, dict.fromkeys(elements, 1.0), str(self.ledger), scratch)
        self.boxes: dict = {}

    def _fifo(self, path):
        os.mkfifo(path)
        self.fds.append(os.open(path, os.O_RDWR | os.O_NONBLOCK))
        return self.fds[-1]

    def sleeper(self):
        self.procs.append(subprocess.Popen(["sleep", "600"]))
        return self.procs[-1]

    def reap(self, proc):
        proc.terminate()
        proc.wait()

    def start(self, element="e", nonce="n1", max_jobs=3):
        box = self.boxes[element] = self.sleeper()
        if self.mode == "dec":
            self.row(self.decisions, element=element, decision="proxied", pid=box.pid, nonce=nonce, max_jobs=max_jobs)
            self.broker._scan_decisions()
        else:
            self.broker.note_running(element, max_jobs)

    def exit(self, element="e"):
        self.reap(self.boxes[element])
        if self.mode == "dec":
            self.broker._exit_dead_shims(self.broker._dead_shims())
        else:
            self.broker.note_done(element)

    @staticmethod
    def row(path, **fields):
        with open(path, "a") as handle:
            handle.write("\n" + json.dumps(fields) + "\n")

    @staticmethod
    def ident(fd):
        stat = os.fstat(fd)
        return f"{stat.st_dev}:{stat.st_ino}"

    def take(self, fd, pid, n=1, element="", fifo=None, write_row=True, **extra):
        if n:
            assert len(os.read(fd, n)) == n
        if write_row:
            fields = {"event": "acquire", "pid": pid, "tool": "make", "tokens": n, "element": element}
            self.row(self.ledger, **fields, fifo=fifo or self.ident(fd), t=time.time(), **extra)

    @staticmethod
    def count(fd):
        try:
            return len(os.read(fd, 1 << 16))
        except BlockingIOError:
            return 0

    def rows(self, *events):
        out = [json.loads(line) for line in open(self.ledger) if line.strip()]
        return [row for row in out if row.get("event") in events]

    def close(self):
        for proc in self.procs:
            if proc.poll() is None:
                self.reap(proc)
        for fd in self.fds:
            os.close(fd)


@pytest.fixture
def make_rig(tmp_path):
    rigs = []

    def make(**kwargs):
        (tmp_path / str(len(rigs))).mkdir()
        rigs.append(_Rig(tmp_path / str(len(rigs)), **kwargs))
        return rigs[-1]

    yield make
    for rig in rigs:
        rig.close()


@pytest.mark.parametrize("mode", ["dec", "nodec"])
@pytest.mark.parametrize("f_state", ["frun", "fdone"])
def test_a_stale_pid_map_does_not_outrank_the_rows_fifo(make_rig, mode, f_state):
    rig = make_rig(elements=("e", "f"), mode=mode)
    rig.start("e")
    if f_state == "frun":
        rig.broker.note_running("f", 3)
    rig.broker.tick()
    holder = rig.sleeper()
    rig.take(rig.proxy["e"], holder.pid)
    rig.broker.pid_to_element = {holder.pid: "f"}  # a reused host pid, named f
    rig.reap(holder)
    rig.exit("e")
    rig.broker._audit_wrapper_leaks(rig.broker.pid_to_element)
    if f_state == "frun":
        rig.broker.note_done("f")
    rig.broker.stop()
    total = sum(rig.count(fd) for fd in (rig.vault, *rig.proxy.values()))
    assert (total, rig.broker.surplus) == (rig.pool, 0)


@pytest.mark.parametrize("tagged", [True, False])
def test_a_foreign_fifo_is_closed_not_refunded_to_the_vault(make_rig, tagged):
    rig = make_rig()
    private = rig._fifo(rig.ledger.parent / "make-own")
    os.write(private, b"+++")
    rig.broker.note_running("e", 3)
    rig.broker.tick()
    holder = rig.sleeper()
    rig.take(private, holder.pid, element="e" if tagged else "")
    rig.reap(holder)
    rig.broker._audit_wrapper_leaks(rig.broker.pid_to_element)
    rig.broker.note_done("e")
    rig.broker.stop()
    assert (rig.count(rig.vault), rig.broker.surplus) == (rig.pool, 0)


def _jsonl(path, row):
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(row) + "\n")


def _giveback_rig(tmp_path, acquired):
    """a.bst's sandbox is granted 3 and drained with H's 3 unclaimed; `acquired` says whether H's row landed."""
    _path, vault, _ = _io.open_jobserver(4, str(tmp_path))
    proxies = _io.create_jobserver_proxies(str(tmp_path / "px"), {"a.bst": "make"})
    ledger, decisions = tmp_path / "ledger.jsonl", tmp_path / "decisions.jsonl"
    ledger.touch()
    scratch = {"decisions": str(decisions), "proxies_dir": str(tmp_path / "px")}
    broker = Broker(vault, proxies, {"a.bst": 1.0}, str(ledger), scratch)
    shim = {"element": "a.bst", "decision": "jobserver", "max_jobs": 4, "pid": os.getpid()}
    _jsonl(decisions, shim | {"start": audit_mod._start_time(os.getpid()), "nonce": "0000000000000007"})
    broker.poll()
    client = os.open(tmp_path / "px" / "a.bst.fifo", os.O_RDWR | os.O_NONBLOCK)
    assert len(os.read(client, 3)) == 3
    holder = {"tool": "make", "pid": os.getpid(), "inv": "3012", "pidns": os.readlink("/proc/self/ns/pid")}
    if acquired:
        _jsonl(ledger, {"event": "acquire", "tokens": 3, "t": 1.0, "element": "a.bst"} | holder)
    (tmp_path / "px" / "a.bst.0000000000000007.done").touch()
    broker.poll()
    assert broker.debt == {"a.bst": {"unclaimed": 3}}, broker.debt
    return broker, ledger, client, holder, vault


def _twin_acquire(ledger, holder):
    twin = {"tool": "make", "pid": 1, "inv": "77", "pidns": holder["pidns"]}
    _jsonl(ledger, {"event": "acquire", "tokens": 2, "t": 2.0, "element": "a.bst", "fifo": "0:0"} | twin)


@pytest.mark.parametrize("when", ["mid_drain", "before_drain"])
def test_a_tagged_vault_acquire_does_not_shrink_the_proxys_room(tmp_path, monkeypatch, when):
    broker, ledger, client, holder, vault = _giveback_rig(tmp_path, True)
    if when == "before_drain":
        _twin_acquire(ledger, holder)
    else:
        counts, calls = broker._counts, []

        def hooked(element):
            calls.append(1)
            out = counts(element)
            if len(calls) == 1:
                _twin_acquire(ledger, holder)
            return out

        monkeypatch.setattr(broker, "_counts", hooked)
    _jsonl(ledger, {"event": "release", "tokens": 3, "t": 2.0} | holder)
    os.write(client, b"+++")
    try:
        broker.stop()
        assert broker.surplus == 0, f"honest give-back booked surplus {broker.surplus}"
    finally:
        os.close(client)
        os.close(vault)
