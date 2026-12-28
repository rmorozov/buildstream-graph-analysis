"""UX-1455: `Broker.note_done` writes a `leaked` row with `pid: null` for
tokens a sandbox died holding; the next tick's wrapper audit read it
with `int(None)`, raised TypeError, and the broker thread died - every
later grant lost for the rest of the run. Real FIFOs, real ledger. UX-1910: a hand-off holder alive across
its sandbox's exit is paid once.
"""

import json
import os
import subprocess
import time

import pytest

from tools.jobserver import _io
from tools.jobserver import audit as audit_mod
from tools.jobserver import broker as broker_mod


def _broker(tmp_path):
    path, vault, _ = _io.open_jobserver(4, str(tmp_path))
    proxies = _io.create_jobserver_proxies(str(tmp_path / "px"), {"a.bst": "make", "b.bst": "make"})
    broker = broker_mod.Broker(vault, proxies, {"a.bst": 1, "b.bst": 2}, ledger_path=str(tmp_path / "ledger.jsonl"))
    return broker, vault, proxies


def _die_holding_one(broker, proxies):
    broker.note_running("a.bst")
    broker.tick()
    os.read(proxies["a.bst"], 1)
    broker.note_done("a.bst")


def test_the_tick_after_a_sandbox_exit_leak_still_grants(tmp_path):
    broker, vault, proxies = _broker(tmp_path)
    _die_holding_one(broker, proxies)
    broker.note_running("b.bst")
    broker.tick()
    assert broker.granted["b.bst"] == 3, "the next element gets the whole pool"


def test_the_running_thread_survives_a_sandbox_exit_leak(tmp_path):
    broker, vault, proxies = _broker(tmp_path)
    _die_holding_one(broker, proxies)
    broker.start()
    time.sleep(3 * broker.interval_s)
    alive = broker._thread.is_alive()
    broker.stop()
    assert alive, "the broker thread died on its own ledger row"


def test_a_wrapper_row_with_a_real_pid_is_still_audited(tmp_path):
    """The positive side: skipping `null` must not skip a dead holder."""
    broker, vault, proxies = _broker(tmp_path)
    _die_holding_one(broker, proxies)
    broker.note_running("b.bst")
    broker.tick()
    os.read(proxies["b.bst"], 2)
    child = os.fork()
    if child == 0:
        os._exit(0)
    os.waitpid(child, 0)
    with open(broker.ledger_path, "a", encoding="utf-8") as ledger:
        ledger.write(f'{{"event":"acquire","tool":"ld.lld","pid":{child},"tokens":2,"t":0}}\n')
    broker.tick({child: "b.bst"})
    assert _io._readable_tokens(proxies["b.bst"]) == 3, "the dead holder's 2 go back to its proxy"


def _dead_pid():
    child = os.fork()
    if child == 0:
        os._exit(0)
    os.waitpid(child, 0)
    return child


def _acquire_row(path, pid, tokens, **fields):
    row = {"event": "acquire", "tool": "ld.lld", "pid": pid, "tokens": tokens, "t": time.time()}
    row.update(fields)
    with open(path, "a", encoding="utf-8") as ledger:
        ledger.write(json.dumps(row) + "\n")


@pytest.mark.parametrize("owner", ["row", "pid_map"])
def test_a_holder_its_sandbox_exit_paid_is_never_paid_again(tmp_path, owner):
    """The review's case: A granted 3, a holder took 2 and died with A; B's next grant is the pool, not 2 more."""
    broker, vault, proxies = _broker(tmp_path)
    broker.note_running("a.bst")
    broker.tick()
    assert broker.granted["a.bst"] == 3
    os.read(proxies["a.bst"], 2)
    pid = _dead_pid()
    if owner == "row":
        _acquire_row(broker.ledger_path, pid, 2, element="a.bst")
    else:
        _acquire_row(broker.ledger_path, pid, 2)
        broker.pid_to_element = {pid: "a.bst"}
    broker.note_done("a.bst")
    assert _io._readable_tokens(vault) == 3
    broker.note_running("b.bst")
    broker.tick(broker.pid_to_element)
    assert broker.granted["b.bst"] == 3, "the exit refund and the audit paid the same two tokens"
    assert _io._readable_tokens(vault) + _io._readable_tokens(proxies["b.bst"]) == 3
    rows = [json.loads(line) for line in open(broker.ledger_path, encoding="utf-8") if line.strip()]
    assert [r["cause"] for r in rows if r["event"] == "closed"] == ["sandbox_exit"]
    assert [r for r in rows if r["event"] == "leaked" and r.get("pid") is not None] == []


def test_a_live_hand_off_holder_across_its_sandbox_exit_is_paid_once(tmp_path):
    """UX-1910: relay_main's rows closed by its release, the holder's acquire open under its own pid and start, and
    the sandbox exits with the holder alive: the host's number for its pid says nothing of it, and its tokens are paid once, under `sandbox_exit`, never again."""
    broker, vault, proxies = _broker(tmp_path)
    broker.note_running("a.bst")
    broker.tick()
    os.read(proxies["a.bst"], 2)
    relay_main, relay = _dead_pid(), {"tool": "make-relay", "element": "a.bst", "subpool": "1:2", "width": 4}
    relay |= {"inv": str(_dead_pid()), "pidns": "pid:[1]"}  # in its sandbox: the exit is its end, whatever this pid is
    for event in ("acquire", "acquire", "release"):
        _acquire_row(broker.ledger_path, relay_main, 2 if event == "release" else 1, event=event, **relay)
    holder = subprocess.Popen(["sleep", "30"])
    try:
        start = int(open(f"/proc/{holder.pid}/stat").read().rsplit(")", 1)[1].split()[19])
        _acquire_row(broker.ledger_path, holder.pid, 2, start=start, **relay)
        broker.note_done("a.bst")
        assert _io._readable_tokens(vault) == 3, "the sandbox exit pays the holder's 2 once"
        broker.note_running("b.bst")
        broker.tick()
    finally:
        holder.kill()
        holder.wait()
    broker.tick()
    assert broker.granted["b.bst"] == 3 and _io._readable_tokens(vault) + _io._readable_tokens(proxies["b.bst"]) == 3
    rows = [json.loads(line) for line in open(broker.ledger_path, encoding="utf-8") if line.strip()]
    assert [r["cause"] for r in rows if r["event"] == "closed"] == ["sandbox_exit"], rows
    assert [r for r in rows if r["event"] == "leaked" and r.get("pid") is not None] == [], rows


@pytest.mark.parametrize(
    ("tool", "inv", "pidns", "alive", "free"),
    [
        ("make-relay", "dead", "pid:[1]", False, True),
        ("make-relay", "live", "pid:[1]", False, False),  # UX-2043: its copies run on in its sandbox
        ("make-relay", "live", "", False, False),
        ("make-relay", "live", "host", False, False),
        ("make-relay", "dead", "host", True, False),  # no sandbox between: its own process is still there
        ("make-relay", "dead", "host", False, True),
        ("make-relay", "x", "host", False, True),  # no invocation recorded: judged as any holder
        ("make-relay", "", "", True, False),
        ("make-relay", "", "", False, True),
        ("make", "live", "host", False, True),
    ],
)
def test_a_relays_tokens_are_free_once_its_sandbox_is_gone(tool, inv, pidns, alive, free):
    """In every reader: the audit's test and the final row's."""
    dead = _dead_pid()
    names = {"dead": str(dead), "live": str(os.getpid())}
    pidns = audit_mod._host_pid_namespace() if pidns == "host" else pidns
    key = (os.getpid() if alive else dead, names.get(inv, inv), pidns)
    assert audit_mod._tokens_are_free(key, tool, lambda: ({}, set())) == free
    assert audit_mod._judged_at_read({key: (tool, 2, "a.bst")})[0] == ({key: 2} if free else {})
