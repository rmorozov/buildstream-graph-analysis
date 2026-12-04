"""UX-1459: the leak audit reads each ledger row once - a file offset and
the outstanding holders carry from one audit to the next - and walks
`/proc` only for a holder outstanding in a pid namespace not the host's
whose sandbox still lives. Counted rows and counted walks, not timings.
"""

import builtins
import errno
import fcntl
import json
import os
import subprocess

import pytest

from tests import jobserver_harness
from tools.jobserver import _io
from tools.jobserver import audit as audit_mod
from tools.jobserver import broker as broker_mod
from tools.jobserver import controller as controller_mod

_HOST_NS = os.readlink("/proc/self/ns/pid")


class _Counted:
    """A ledger handle that counts the rows (newlines) it hands its reader."""

    def __init__(self, real, counter):
        self._real, self._counter = real, counter

    def _count(self, data):
        self._counter["rows"] += data.count(b"\n" if isinstance(data, bytes) else "\n")
        return data

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._real.close()

    def __iter__(self):
        return self

    def __next__(self):
        return self._count(next(self._real))

    def read(self, *args):
        return self._count(self._real.read(*args))

    def readline(self, *args):
        return self._count(self._real.readline(*args))

    def readlines(self, *args):
        lines = self._real.readlines(*args)
        self._counter["rows"] += len(lines)
        return lines

    def __getattr__(self, name):
        return getattr(self._real, name)


def _count_reads(monkeypatch, path):
    counter = {"rows": 0}
    real = builtins.open

    def counted(file, mode="r", *args, **kwargs):
        handle = real(file, mode, *args, **kwargs)
        return _Counted(handle, counter) if str(file) == str(path) and "r" in mode else handle

    monkeypatch.setattr(builtins, "open", counted)
    return counter


def _count_walks(monkeypatch):
    walks = []
    real = audit_mod._pid_namespace_members

    def walk():
        walks.append(1)
        return real()

    jobserver_harness.patch_actors(monkeypatch, "_pid_namespace_members", walk)
    return walks


def _append(path, **row):
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(row) + "\n")


def _lines(path):
    with open(path, encoding="utf-8") as handle:
        return sum(1 for _ in handle)


def _dead_pid():
    child = subprocess.Popen(["true"])
    child.wait()
    return child.pid


def _controller(tmp_path):
    path, vault, _ = _io.open_jobserver(8, str(tmp_path))
    return controller_mod.PoolController(vault, 8, ledger_path=str(tmp_path / "ledger.jsonl")), vault


def _broker(tmp_path):
    path, vault, _ = _io.open_jobserver(8, str(tmp_path))
    proxies = _io.create_jobserver_proxies(str(tmp_path / "px"), {"a.bst": "make"})
    broker = broker_mod.Broker(vault, proxies, {"a.bst": 1}, ledger_path=str(tmp_path / "ledger.jsonl"))
    open(broker.ledger_path, "w", encoding="utf-8").close()
    return broker, vault


def _audit(owner):
    return owner.audit_leaks() if isinstance(owner, controller_mod.PoolController) else owner.tick({})


@pytest.mark.parametrize("make", [_controller, _broker])
def test_each_row_is_read_once_over_twenty_audits(tmp_path, monkeypatch, make):
    owner, vault = make(tmp_path)
    counter = _count_reads(monkeypatch, owner.ledger_path)
    me = os.getpid()
    for tick in range(20):
        for _ in range(3):
            _append(owner.ledger_path, event="acquire", tool="cc", pid=me, tokens=1, t=tick)
        _append(owner.ledger_path, event="release", tool="cc", pid=me, tokens=1, t=tick)
        _append(owner.ledger_path, action="hold", reason="scripted", pool=7)
        _audit(owner)
    assert counter["rows"] == _lines(owner.ledger_path) == 100, "each row is read once, not once per audit"


def test_a_holder_outlives_the_audits_that_no_longer_read_its_row(tmp_path):
    controller, vault = _controller(tmp_path)
    holder = subprocess.Popen(["sleep", "30"])
    os.read(vault, 3)
    _append(controller.ledger_path, event="acquire", tool="ld", pid=holder.pid, tokens=3, t=0)
    for _ in range(5):
        assert controller.audit_leaks() == []
    holder.kill()
    holder.wait()
    assert [row["tokens"] for row in controller.audit_leaks()] == [3]
    assert controller.audit_leaks() == []
    assert _io._readable_tokens(vault) == 7, "refilled once"


def test_a_half_written_row_waits_for_its_newline(tmp_path):
    controller, vault = _controller(tmp_path)
    os.read(vault, 2)
    row = json.dumps({"event": "acquire", "tool": "ld", "pid": _dead_pid(), "tokens": 2, "t": 0})
    with open(controller.ledger_path, "a", encoding="utf-8") as handle:
        handle.write(row[:20])
    assert controller.audit_leaks() == []
    with open(controller.ledger_path, "a", encoding="utf-8") as handle:
        handle.write(row[20:] + "\n")
    assert [row["tokens"] for row in controller.audit_leaks()] == [2]


def _held(controller) -> list:
    """UX-1642 review 3: the tokens of the holders the tail read; after a restart no audit refunds them."""
    return [tokens for _tool, tokens, _element in controller._holders.outstanding.values()]


def test_a_truncated_ledger_is_read_from_its_start(tmp_path):
    controller, vault = _controller(tmp_path)
    for _ in range(10):
        _append(controller.ledger_path, action="hold", reason="scripted", pool=7)
    controller.audit_leaks()
    os.read(vault, 2)
    open(controller.ledger_path, "w", encoding="utf-8").close()
    _append(controller.ledger_path, event="acquire", tool="ld", pid=_dead_pid(), tokens=2, t=0)
    assert controller.audit_leaks() == [] and _held(controller) == [2]  # read, never refunded on a restart


@pytest.mark.parametrize("auditor", ["controller", "broker to the vault", "broker to the proxy"])
def test_a_leaked_row_the_disk_refused_refills_once(tmp_path, monkeypatch, auditor):
    owner, vault = (_controller if auditor == "controller" else _broker)(tmp_path)
    proxy = getattr(owner, "proxy_fds", {}).get("a.bst")
    if auditor == "broker to the proxy":
        owner.note_running("a.bst")
    os.read(vault, 3)
    dead = _dead_pid()
    _append(owner.ledger_path, event="acquire", tool="ld", pid=dead, tokens=3, t=0)
    real = builtins.open

    def full(file, mode="r", *args, **kwargs):
        if str(file) == owner.ledger_path and "a" in mode:
            raise OSError(errno.ENOSPC, "No space left on device")
        return real(file, mode, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", full)
    for _ in range(3):
        owner.audit_leaks() if auditor == "controller" else owner.tick({dead: "a.bst"})
    held = _io._readable_tokens(proxy) if proxy is not None else 0
    assert _io._readable_tokens(vault) + held == 7, "one refill, though its row never landed"


@pytest.mark.parametrize("make", [_controller, _broker])
def test_a_host_holder_walks_no_proc(tmp_path, monkeypatch, make):
    owner, vault = make(tmp_path)
    _append(owner.ledger_path, event="acquire", tool="cc", pid=os.getpid(), inv="", pidns=_HOST_NS, tokens=1, t=0)
    walks = _count_walks(monkeypatch)
    for _ in range(5):
        _audit(owner)
    assert len(walks) == 0, "a holder in the host's own namespace is judged by kill(pid, 0)"


def test_a_holder_whose_sandbox_is_gone_walks_no_proc(tmp_path, monkeypatch):
    controller, vault = _controller(tmp_path)
    os.read(vault, 1)
    _append(controller.ledger_path, event="acquire", tool="cc", pid=5, inv=str(_dead_pid()), pidns="pid:[1]", tokens=1)
    walks = _count_walks(monkeypatch)
    assert [row["tokens"] for row in controller.audit_leaks()] == [1]
    assert len(walks) == 0, "a gone sandbox decides alone"


def test_a_live_namespaced_holder_walks_until_it_releases(tmp_path, monkeypatch):
    controller, vault = _controller(tmp_path)
    holder = {"pid": 5, "inv": str(os.getpid()), "pidns": "pid:[1]", "tokens": 1, "t": 0}
    _append(controller.ledger_path, event="acquire", tool="cc", **holder)
    walks = _count_walks(monkeypatch)
    for _ in range(3):
        controller.audit_leaks()
    _append(controller.ledger_path, event="release", tool="cc", **holder)
    for _ in range(3):
        controller.audit_leaks()
    assert len(walks) == 3, "one walk per audit while the holder is out, none after"


def _sized(length, **row):
    """`row` as one JSON line padded to `length` bytes with its newline."""
    text = json.dumps({**row, "pad": ""})
    return json.dumps({**row, "pad": "x" * (length - len(text) - 1)}) + "\n"


def test_a_truncated_ledger_regrown_past_the_offset_is_read_from_its_start(tmp_path):
    """Same inode, longer than before: the bytes before the offset are not the ones read."""
    controller, vault = _controller(tmp_path)
    holder = subprocess.Popen(["sleep", "30"])
    _append(controller.ledger_path, event="acquire", tool="ld", pid=holder.pid, tokens=2, t=0)
    for _ in range(10):
        _append(controller.ledger_path, action="hold", reason="before", pool=7)
    assert controller.audit_leaks() == []
    open(controller.ledger_path, "w", encoding="utf-8").close()
    _append(controller.ledger_path, event="acquire", tool="ld", pid=_dead_pid(), tokens=1, t=0)
    for _ in range(30):
        _append(controller.ledger_path, action="hold", reason="after", pool=6)
    holder.kill()
    holder.wait()
    assert controller.audit_leaks() == [] and _held(controller) == [1], "the new head read, the old holder forgotten"


def test_a_relays_rows_rewritten_in_place_are_read_again(tmp_path):
    """Breaker, round 184: a relay's rows differ only in `event` and `t`, both outside a row's last 64 bytes - the
    same inode rewritten to the same length was taken for the file read, three phantom tokens still outstanding."""
    path = tmp_path / "ledger.jsonl"
    relay = {"tool": "make-relay", "pid": 7, "tokens": 1, "inv": "inv-1", "pidns": "pid:[4026531836]"}
    relay.update(element="e.bst", subpool="15:74805", width=8)

    def write(events, t, mode):
        with open(path, mode, encoding="utf-8") as handle:
            handle.write(
                "".join(f"\n{json.dumps({'event': e, 't': t + n * 1e-9, **relay})}\n" for n, e in enumerate(events))
            )

    write(["acquire"] * 3, 1.0, "w")
    tail = audit_mod._HolderTail(str(path))
    assert tail.refresh() == {(7, "inv-1", "pid:[4026531836]"): ("make-relay", 3, "e.bst")}
    write(["acquire", "release", "release"], 2.0, "r+")  # same inode, same length, same last 64 bytes
    assert tail.refresh() == {} == audit_mod._HolderTail(str(path)).refresh()


def test_a_ledger_rotated_to_a_new_inode_is_read_from_its_start(tmp_path):
    """A new file whose bytes before the old offset happen to match: only the inode tells them apart."""
    controller, vault = _controller(tmp_path)
    hold = _sized(120, action="hold", reason="same", pool=7)
    with open(controller.ledger_path, "a", encoding="utf-8") as handle:
        handle.write(hold * 10)
    controller.audit_leaks()
    rotated = tmp_path / "rotated.jsonl"
    rotated.write_text(_sized(120, event="acquire", tool="ld", pid=_dead_pid(), tokens=1, t=0) + hold * 10)
    os.replace(rotated, controller.ledger_path)
    assert controller.audit_leaks() == [] and _held(controller) == [1]  # read, never refunded on a restart


def test_a_partial_refill_stays_owed_in_memory(tmp_path, monkeypatch):
    """The `leaked` row with its `shortfall` refused by the disk: the 5,904 are still owed."""
    jobserver_harness.patch_actors(monkeypatch, "_PUT_WAIT_S", 0.05)
    read_end, full = os.pipe()
    fcntl.fcntl(full, fcntl.F_SETPIPE_SZ, 65536)
    os.write(full, b"x" * 61440)
    controller = controller_mod.PoolController(full, 2, ledger_path=str(tmp_path / "ledger.jsonl"))
    _append(controller.ledger_path, event="acquire", tool="ld", pid=_dead_pid(), tokens=10_000, t=0)
    real = builtins.open

    def full_disk(file, mode="r", *args, **kwargs):
        if str(file) == controller.ledger_path and "a" in mode:
            raise OSError(errno.ENOSPC, "No space left on device")
        return real(file, mode, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", full_disk)
    landed = [row["tokens"] for row in controller.audit_leaks()]
    os.read(read_end, 65536)
    landed += [row["tokens"] for row in controller.audit_leaks()]
    landed += [row["tokens"] for row in controller.audit_leaks()]
    assert landed == [4096, 5904]


def test_a_ledger_ending_in_a_blank_line_truncated_is_read_from_its_start(tmp_path):
    """No bytes before the offset to compare: the size alone tells a truncation."""
    controller, vault = _controller(tmp_path)
    for _ in range(10):
        _append(controller.ledger_path, action="hold", reason="before", pool=7)
    with open(controller.ledger_path, "a", encoding="utf-8") as handle:
        handle.write("\n")
    controller.audit_leaks()
    open(controller.ledger_path, "w", encoding="utf-8").close()
    _append(controller.ledger_path, event="acquire", tool="ld", pid=_dead_pid(), tokens=1, t=0)
    assert controller.audit_leaks() == [] and _held(controller) == [1]  # read, never refunded on a restart


def test_a_closed_row_closes_its_holder_in_the_tail(tmp_path):
    """A sandbox exit's `closed` row, as `note_done` writes it, closes its key alone - read, never popped."""
    ledger = str(tmp_path / "ledger.jsonl")
    tail = audit_mod._HolderTail(ledger)
    for inv, pidns, element in (("100", "pid:[1]", "a.bst"), ("200", "pid:[2]", "b.bst")):
        _append(ledger, event="acquire", tool="ld", pid=5, tokens=2, t=0, inv=inv, pidns=pidns, element=element)
    assert len(tail.refresh()) == 2
    key = (5, "100", "pid:[1]")
    _append(
        ledger,
        **{"event": "closed", "element": "a.bst", "tool": "ld", "pid": key[0], "tokens": 2}
        | {"cause": "sandbox_exit", "t": 0.0}
        | audit_mod._holder_fields(key),
    )
    assert list(tail.refresh()) == [(5, "200", "pid:[2]")], "carried state"
    assert list(audit_mod._outstanding_wrapper_holders(ledger)) == [(5, "200", "pid:[2]")], "read from the start"
