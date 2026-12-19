"""UX-2271: the meter shares N virtual cores by processor sharing and never runs more than N.

A seeded walk (20 seeds x 400 steps) on a virtual clock, socketpairs and a scripted runnable reader holds
the accountant clauses at every step against an oracle kept here; closed forms and the cost lookup follow.
"""

import bisect
import errno
import json
import math
import os
import random
import shutil
import signal
import socket
import subprocess
import sys
import time
from urllib.parse import quote

import pytest

from tools.vcpu import accountant as acc

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RC = min(4, len(os.sched_getaffinity(0)))
TOPO = {
    "defaults": {"cc1": 0.5, "as": 0.2, "link": 0.4, "lto1": 0.6},
    "probe_s": 0,
    "steps": {
        "e1.bst": {
            "cc1": {"k0": 0.013, "k1": 0.2, "k2": 1.0, "k3": 0.0},
            "as": {"k0": 0.05},
            "lto1": {"ltrans3": 0.7},
        }
    },
}
WALK_KEYS = ["k0", "k1", "k2", "k3", "/tmp/ccAb12.o", "CMakeFiles/x/a.c", "x/CMakeFilesBar/a.o", "undeclared"]


def expected_cost(kind, element, key):
    declared = TOPO["steps"].get(element, {}).get(kind, {})
    if key in declared:
        return declared[key]
    if key.startswith("/tmp/cc") or "CMakeFiles" in key.split("/"):
        return 0.0
    return TOPO["defaults"].get(kind, 0)


class Clock:
    def __init__(self):
        self.v = 0.0

    def __call__(self):
        return 1000.0 + self.v


class Integrals:
    """What the segment hook sees, integrated by the guard's own formulas."""

    def __init__(self, n, rc):
        self.n, self.rc, self.busy, self.prog, self.total = n, rc, 0.0, 0.0, 0.0

    def __call__(self, t0, t1, r, b, t, rate, _busy):
        dt = t1 - t0
        assert rate * (r + b + t) <= self.n + 1e-9, "rates sum past N"
        assert r * rate <= self.n * r / (r + b + t) + 1e-9 if r else True
        assert t <= self.rc, "T past real CPUs"
        self.busy += min(self.n, r + b + t) * dt * acc.HZ
        self.prog += r * rate * dt
        self.total += self.n * dt * acc.HZ


STARTED = {"procs": [], "dirs": []}


def _default_signals():
    """A child that must see INT and HUP as a terminal would: a backgrounded pytest passes them on ignored."""
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    signal.signal(signal.SIGHUP, signal.SIG_DFL)


@pytest.fixture(autouse=True)
def nothing_the_case_started_survives():
    """Stop every accountant the case started (TERM, then KILL after 10 s) and demand its control directory gone."""
    STARTED["procs"].clear()
    STARTED["dirs"].clear()
    yield
    killed = []
    for proc in STARTED["procs"]:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(10)
                killed.append(proc.pid)
        for stream in (proc.stdout, proc.stderr):
            if stream:
                stream.close()
    alive = [p.pid for p in STARTED["procs"] if p.poll() is None]
    left = [d for d in STARTED["dirs"] if os.path.exists(d)]
    for d in left:
        shutil.rmtree(d, ignore_errors=True)
    assert not killed and not alive and not left, f"killed {killed}, alive {alive}, control dirs left {left}"


@pytest.fixture
def make(tmp_path):
    made = []

    def factory(n, runnable=lambda t: 1, tenant=(), rc=RC, t_cap=None, hook=None, topo=TOPO, jitter=0.0):
        clk = Clock()
        mdir = tmp_path / f"m{len(made)}"
        m = acc.Meter(
            mdir, n, topo, tenant=tenant, real_cpus=rc, t_cap=t_cap, clock=clk, wall=lambda: 1.7e9 + clk.v,
            runnable=runnable, segment_hook=hook, jitter_sigma=jitter, seed=7,
        )  # fmt: skip
        m.start()
        made.append(m)
        STARTED["dirs"].append(m.control_dir)
        m.clk, m.dir = clk, mdir
        m.listen_dir = tmp_path / f"l{len(made)}"
        os.makedirs(m.listen_dir)
        reply = m.control(["listen", str(m.listen_dir), m.nonce])
        assert reply == f"ok 1 {m.nonce}", reply
        return m

    yield factory
    for m in made:
        m.hook = None
        m.close()


class Client:
    def __init__(self, meter, lid=1):
        self.c, srv = socket.socketpair()
        self.c.setblocking(False)
        self.m, self.lid, self.text, self.eof, self.shut = meter, lid, "", False, False
        self.conn = meter.attach(srv, lid)

    def send(self, line):
        self.c.sendall(line if isinstance(line, bytes) else line.encode())
        self.m.on_readable(self.conn)

    def charge(self, kind="cc1", element="e1.bst", key="k2", width=1):
        t0 = round((self.m.mono0 + self.m.t) * 1e9)
        self.send(f"charge {kind} {element} {key} {width} {t0}\n")

    def drain(self):
        while not self.eof and not self.shut:
            try:
                data = self.c.recv(65536)
            except BlockingIOError:
                break
            if not data:
                self.eof = True
            self.text += data.decode()
        return self.text.splitlines()

    def done_ns(self):
        for ln in self.drain():
            if ln.startswith("done "):
                return int(ln.split()[1])
        return None

    def close(self):
        self.drain()
        self.shut = True
        self.c.close()
        self.m.on_readable(self.conn)


def send_long(client):
    """A line of the cap's size and no newline, read as the loop reads it: 8192 bytes a recv, none left unread."""
    client.send(b"charge cc1 e1.bst " + b"x" * (acc.MAX_REQ - 18))
    while not client.eof:
        client.m.on_readable(client.conn)
        client.drain()


def advance(m, dt):
    m.clk.v += dt
    m.run_until(m.rel())


# --- closed forms ------------------------------------------------------------------------------------
def test_n1_costs_1_and_2_end_at_2_and_3(make):
    m = make(1, topo={"steps": {"e1.bst": {"cc1": {"x": 1.0, "y": 2.0}}}})
    ca, cb = Client(m), Client(m)
    ca.charge(key="x")
    cb.charge(key="y")
    advance(m, 10)
    assert abs(ca.done_ns() - 2e9) < 1e3 and abs(cb.done_ns() - 3e9) < 1e3


def test_n2_three_of_1_end_at_1_5(make):
    m = make(2)
    cs = [Client(m) for _ in range(3)]
    for c in cs:
        c.charge(key="k2")
    advance(m, 3)
    assert [round(c.done_ns() / 1e9, 6) for c in cs] == [1.5, 1.5, 1.5]


def test_a_tenant_of_n_cores_halves_every_rate(make):
    m = make(4, tenant=[[0.0, 100.0, 4, 0]])
    cs = [Client(m) for _ in range(4)]
    for c in cs:
        c.charge(key="k2")
    advance(m, 5)
    assert [round(c.done_ns() / 1e9, 6) for c in cs] == [2.0] * 4


def test_runnable_3_at_n16_with_14_charging_reads_busy_16(make):
    m = make(16, runnable=lambda t: 3)
    cs = [Client(m) for _ in range(14)]
    for c in cs:
        c.charge(key="k2")
    advance(m, 0.5)
    st = m.state()
    assert st["T"] == 2 and st["R"] == 14 and st["busy"] == 16


def test_runnable_13_on_the_real_cpus_gives_t_of_them(make):
    m = make(16, runnable=lambda t: 13)
    advance(m, 0.5)
    assert m.state()["T"] == RC


def test_a_held_t_cap_may_exceed_the_real_cpus(make):
    if RC < 2:
        pytest.skip("one usable CPU: no real_cpus below the held t_cap")
    m = make(16, runnable=lambda t: 13, rc=RC // 2, t_cap=RC)
    advance(m, 0.5)
    assert m.state()["T"] == RC


def test_an_extrapolated_read_between_writes_equals_the_integral(make):
    m = make(4)
    cs = [Client(m) for _ in range(2)]
    for c in cs:
        c.charge(key="k2")
    m.clk.v = 0.012
    m.run_until(m.rel())
    busy, total = acc.read_sample(m.dir, now=m.clk())
    assert abs(busy - 2.4) < 1e-9 and abs(total - 4.8) < 1e-9
    assert abs(busy - m.busy_j) < 1e-9 and abs(total - m.total_j) < 1e-9
    assert acc.read_sample(m.dir, now=m.clk() + 1.0) is None


def test_avg10_after_10_s_oversubscribed_matches_the_recurrence(make):
    m = make(1, topo={"steps": {"e1.bst": {"cc1": {"big": 1e6}}}})
    for c in [Client(m) for _ in range(2)]:
        c.charge(key="big")
    advance(m, 10.5)
    a = 0.0
    for _ in range(5):
        a = a * math.exp(-0.2) + 100 * (1 - math.exp(-0.2))
    got = float(open(os.path.join(m.dir, "pressure", "cpu")).read().split("avg10=")[1].split()[0])
    assert abs(got - a) < 0.01, (got, a)


# --- the cost lookup (P4-2) --------------------------------------------------------------------------
def test_a_miss_charges_the_probe_class_or_the_kinds_default_and_is_counted(make):
    m = make(64)
    probe, ltrans, undeclared, foo = Client(m), Client(m), Client(m), Client(m)
    probe.charge(kind="as", key="/tmp/ccAb12.o")
    ltrans.charge(kind="lto1", key="ltrans3")
    undeclared.charge(kind="cc1", key="nope")
    foo.charge(kind="foo", key="k0")
    advance(m, 2)
    assert probe.done_ns() == 0
    assert abs(ltrans.done_ns() - 0.7e9) < 1e3
    assert abs(undeclared.done_ns() - 0.5e9) < 1e3
    assert "err nokind" in foo.drain()
    assert m.misses == {"as": {"probe": 1}, "cc1": {"default": 1}}
    Client(m).charge(kind="cc1", key="CMakeFiles/a/b.c")
    assert m.misses["cc1"] == {"default": 1, "probe": 1}
    Client(m).charge(kind="cc1", key="x/CMakeFilesBar/a.o")  # a substring, not a component
    assert m.misses["cc1"] == {"default": 2, "probe": 1}


def test_jitter_is_deterministic_per_seed_kind_element_key():
    a = acc.jitter(7, 0.1, "cc1", "e1.bst", "k0")
    assert a == acc.jitter(7, 0.1, "cc1", "e1.bst", "k0") != acc.jitter(7, 0.1, "cc1", "e1.bst", "k1")
    assert acc.jitter(7, 0.0, "cc1", "e1.bst", "k0") == 1.0


# --- the control plane -------------------------------------------------------------------------------
def test_mark_and_drop_and_nonce_and_long_requests(make):
    m = make(4)
    assert m.control(["listen", str(m.listen_dir), "bad"]) == "err nonce"
    assert m.control(["listen", str(m.listen_dir), m.nonce]).startswith("err bind")  # vcpu.sock exists
    c = Client(m)
    c.charge(key="k2")
    assert m.control(["mark", "a"]) == "err live 1 1"
    assert m.control(["drop", "1"]) == "ok 1"
    assert m.control(["drop", "1"]) == "err id"
    assert not any(ln.startswith("done") for ln in c.drain())
    assert m.control(["mark", "a"]) == "ok"
    os.makedirs(str(m.listen_dir) + "2")
    assert m.control(["listen", str(m.listen_dir) + "2", m.nonce]) == f"ok 2 {m.nonce}"
    big = Client(m, lid=2)
    send_long(big)
    assert big.drain() == ["err long"]
    escaped = Client(m, lid=2)
    escaped.charge(key="%41" * 4000)  # 12000 bytes: an escaped key past the old 4096
    m.on_readable(escaped.conn)  # the rest, a recv of 8192 at a time
    assert escaped.drain() == [] and m.R() == 1  # taken as a charge, not refused as long


def test_an_event_for_a_listener_dropped_earlier_in_the_batch_is_ignored(make):
    m = make(4)
    assert m.control(["drop", "1"]) == "ok 0"
    m.on_acceptable("lst", 1)
    m2 = make(4)
    m2.control(["stop"])
    m2.on_acceptable("lst", 1)


def test_nothing_follows_the_closing_row_after_stop(make):
    m = make(4)
    c = Client(m)
    c.charge(key="k2")
    assert m.control(["stop"]) == "ok"
    advance(m, 1)
    m.run_until(m.rel())
    rows = [json.loads(ln) for ln in open(os.path.join(m.dir, "records.jsonl"))]
    assert rows[-1]["row"] == "closing" and [r["row"] for r in rows].count("closing") == 1


def test_a_full_fd_table_pauses_the_listener_instead_of_spinning(make, monkeypatch):
    m = make(4)

    def boom(self):
        raise OSError(errno.EMFILE, "Too many open files")

    monkeypatch.setattr(socket.socket, "accept", boom)
    m.on_acceptable("lst", 1)
    assert len(m.paused) == 1 and m.listeners[1]["sock"] not in [k.fileobj for k in m.sel.get_map().values()]
    monkeypatch.undo()
    m.resume_paused()
    assert len(m.paused) == 1  # not yet 100 ms
    advance(m, 0.2)
    m.resume_paused()
    assert not m.paused and m.listeners[1]["sock"] in [k.fileobj for k in m.sel.get_map().values()]


def test_a_listener_binds_by_fchdir_under_a_deep_directory(make, tmp_path):
    m = make(4)
    deep = tmp_path / ("d" * 50) / ("e" * 50) / ("f" * 50)
    os.makedirs(deep)
    assert len(str(deep)) > 108
    reply = m.control(["listen", str(deep), m.nonce])
    assert reply == f"ok 2 {m.nonce}", reply
    cwd = os.getcwd()
    cl = socket.socket(socket.AF_UNIX)
    try:
        os.chdir(deep)
        cl.connect("vcpu.sock")
    finally:
        os.chdir(cwd)
    m.on_acceptable("lst", 2)
    t0 = round((m.mono0 + m.t) * 1e9)
    cl.sendall(f"charge cc1 e1.bst k0 1 {t0}\n".encode())
    (conn,) = m.listeners[2]["conns"]
    m.on_readable(conn)
    advance(m, 0.1)
    assert cl.recv(100).decode().startswith("done ")
    assert os.getcwd() == cwd


def test_a_charge_row_records_start_lag_and_one_end(make):
    m = make(4)
    c = Client(m)
    m.clk.v = 0.5
    t0 = round((m.mono0 + 0.5 - 0.003) * 1e9)
    c.send(f"charge cc1 e1.bst k0 1 {t0}\n")
    advance(m, 1)
    m.close_row()
    rows = [json.loads(ln) for ln in open(os.path.join(m.dir, "records.jsonl"))]
    (row,) = [r for r in rows if r["row"] == "charge"]
    assert abs(row["start_lag_ms"] - 3.0) < 0.01 and sum(k in row for k in ("done", "eof", "drop")) == 1
    assert rows[-1]["row"] == "closing" and any(r["row"] == "tick" for r in rows)


def _start_ticks(pid):
    with open(f"/proc/{pid}/stat", encoding="utf-8") as fh:
        return int(fh.read().rpartition(")")[2].split()[19])


def test_a_charge_row_carries_the_peers_start_ticks_and_invocation_as_its_hook_logs_them(make):
    """Codex pass 3 on #427: `ident.proc_key` joins a charge to the hook's (inv, pid, start), so the meter books all three."""
    env = {**os.environ, "BST_TRACE_INVOCATION": "boxQ"}
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], env=env)
    try:
        deadline = time.monotonic() + 5  # exec closes the errpipe before it maps the new environ: wait for argv
        while b"time.sleep" not in open(f"/proc/{child.pid}/cmdline", "rb").read() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert acc.peer_identity(child.pid) == (_start_ticks(child.pid), "boxQ")
    finally:
        child.kill()
        child.wait()
    m = make(4)
    Client(m).charge()
    advance(m, 1)
    m.close_row()
    rows = [json.loads(ln) for ln in open(os.path.join(m.dir, "records.jsonl"))]
    (row,) = [r for r in rows if r["row"] == "charge"]
    with open("/proc/self/environ", "rb") as fh:
        own = dict(kv.partition(b"=")[::2] for kv in fh.read().split(b"\0") if kv)
    assert row["peer_start"] == _start_ticks(os.getpid())
    assert row["peer_inv"] == own.get(b"BST_TRACE_INVOCATION", b"").decode()
    assert {r["life"] for r in rows} == {m.life}, "every row names its meter's lifetime"


# --- the walk ----------------------------------------------------------------------------------------
def _nudge(t, tenant):
    """Keep step times off the tick grid and the tenant edges the oracle cannot order."""
    while abs(t / acc.TICK - round(t / acc.TICK)) < 1e-4 or any(abs(t - e) < 1e-6 for w in tenant for e in w[:2]):
        t += 3e-4
    return t


def _walk(make, seed, enospc, monkeypatch):
    rng = random.Random(seed)
    n = rng.choice([1, 2, 4, 13, 16])
    script_t, script_v, t = [], [], 0.0
    while t < 300:
        script_t.append(t)
        script_v.append(rng.choice([0, 1, 2, 3, 5, 12, 13, 14]))
        t += rng.uniform(0.2, 3.0)

    def script(rel):
        return script_v[bisect.bisect_right(script_t, rel) - 1]

    tenant = []
    for _ in range(rng.randint(0, 2)):
        a = rng.uniform(0, 20)
        tenant.append([a, a + rng.uniform(0.1, 6), rng.choice([n / 4, n / 2, 1]), rng.choice([0, 30])])
    ints = Integrals(n, RC)
    m = make(n, runnable=lambda t: script(t - 1000.0), tenant=tenant, hook=ints)
    if enospc:

        def boom(*a, **k):
            raise OSError(28, "No space left on device")

        monkeypatch.setattr(acc, "_atomic_write", boom)
        monkeypatch.setattr(acc, "_append", boom)
    lids = {1: m.listen_dir}
    clients = []  # dicts: client, lid, width, cost, state

    def drain():
        for ch in clients:
            lines = ch["client"].drain()
            new, ch["seen"] = lines[ch.get("seen", 0) :], len(lines)
            for ln in new:
                if ln.startswith("done "):
                    assert ch["state"] in ("live", "done0"), (ch["state"], "a reply after its end")
                    _, vns, cns = ln.split()
                    assert int(cns) == round(ch["cost"] * 1e9)
                    assert int(vns) >= ch["cost"] / ch["width"] * 1e9 - 2
                    if ch["state"] == "live":
                        ch["state"] = "done"

    def check():
        drain()
        t = m.t
        n_ex = int(t / acc.TICK + 1e-9)
        vals = [min(max(script(k * acc.TICK) - 1, 0), RC) for k in range(max(1, n_ex - 9), n_ex + 1)]
        want_t = sum(vals) / len(vals) if vals else 0.0
        want_b = sum(w[2] for w in tenant if w[0] <= t < w[1])
        want_r = sum(ch["width"] for ch in clients if ch["state"] == "live")
        st = m.state()
        assert abs(st["T"] - want_t) < 1e-9 and st["T"] <= RC
        assert abs(st["B"] - want_b) < 1e-9
        assert st["R"] == want_r, ("R is the live threads with work left", st["R"], want_r)
        if st["R"]:
            assert st["R"] * st["rate"] <= n * st["R"] / (st["R"] + st["B"] + st["T"]) + 1e-9
        assert abs(m.busy_j - ints.busy) < 1e-6, ("integral(busy) == integral(min(N, R+B+T))", m.busy_j, ints.busy)
        assert abs(m.total_j - ints.total) < 1e-6
        if not enospc:  # the written busy: the stat file's rate and extrapolated jiffies
            want_busy = min(n, want_r + want_b + want_t)
            with open(os.path.join(m.dir, "stat")) as fh:
                assert abs(json.load(fh)["busy_rate"] - want_busy) < 1e-9
            busy, total = acc.read_sample(m.dir, now=m.clk())
            assert abs(busy - ints.busy) < 1e-6 and abs(total - ints.total) < 1e-6
        assert abs(m.progress_total() - ints.prog) < 1e-9, ("sum(progress) == integral(R x rate)",)

    def new_client(lid=None):
        return Client(m, lid or rng.choice(sorted(lids)))

    for step in range(400):
        dt = rng.choice([0.002, 0.0071, 0.013, 0.047, 0.09, 0.21, 0.37, 0.8])
        t_next = _nudge(m.t + dt * rng.uniform(0.7, 1.3), tenant)
        m.clk.v = t_next
        m.run_until(m.rel())
        drain()
        act = rng.random()
        live = [ch for ch in clients if ch["state"] == "live"]
        doneopen = [ch for ch in clients if ch["state"] in ("done", "done0") and not ch["client"].shut]
        if act < 0.40:
            kind = rng.choice(["cc1", "cc1", "as", "link", "lto1"])
            key = rng.choice(WALK_KEYS)
            width = rng.choice([0, 1, 1, 2, 3, 4])
            c = new_client()
            cost = expected_cost(kind, "e1.bst", key)
            w = n if width == 0 else width
            c.charge(kind=kind, key=key, width=width)
            clients.append(
                {"client": c, "lid": c.lid, "width": w, "cost": cost, "state": "done0" if cost == 0 else "live"}
            )
        elif act < 0.46:
            c = new_client()
            c.charge(kind="foo")
            assert c.drain() == ["err nokind"]
            c.close()
        elif act < 0.49:
            c = new_client()
            send_long(c)
            assert c.drain() == ["err long"] and m.R() == sum(ch["width"] for ch in clients if ch["state"] == "live")
            c.close()
        elif act < 0.55:
            c = new_client()
            c.send("charge cc1 e1.bst k")
            c.close()
        elif act < 0.70 and live:
            ch = rng.choice(live)
            ch["client"].close()
            ch["state"] = "eof"
        elif act < 0.78 and doneopen:
            ch = rng.choice(doneopen)
            ch["client"].close()
        elif act < 0.84 and len(lids) < 3:
            d = m.listen_dir.parent / f"w{seed}-{step}"
            os.makedirs(d)
            reply = m.control(["listen", str(d), m.nonce]).split()
            assert reply[0] == "ok"
            lids[int(reply[1])] = d
        elif act < 0.90 and len(lids) > 1:
            lid = rng.choice(sorted(lids))
            opened = [ch for ch in clients if ch["lid"] == lid and not ch["client"].shut]
            reply = m.control(["drop", str(lid)])
            assert reply == f"ok {len(opened)}", (reply, len(opened))
            del lids[lid]
            for ch in opened:
                if ch["state"] == "live":
                    ch["state"] = "drop"
        elif act < 0.94:
            assert m.control(["mark", "w"]).startswith("err live")
        check()

    drain()
    for ch in clients:
        if not ch["client"].shut:
            ch["client"].close()
            if ch["state"] == "live":
                ch["state"] = "eof"
    m.run_until(m.rel())
    assert m.R() == 0 and not m.charges
    ends = {"done": 0, "eof": 0, "drop": 0}
    for ch in clients:
        ends["done" if ch["state"] in ("done", "done0") else ch["state"]] += 1
    if enospc:
        assert m.write_errors > 0
        return
    m.close_row()
    rows = [json.loads(ln) for ln in open(os.path.join(m.dir, "records.jsonl"))]
    for r in rows:
        if r["row"] == "tick":
            assert abs(r["busy"] - min(n, r["R"] + r["B"] + r["T"])) < 1e-9, "the tick row's busy"
    crow = [r for r in rows if r["row"] == "charge"]
    assert all(sum(k in r for k in ends) == 1 for r in crow), "one end per charge"
    for k in ends:
        assert sum(k in r for r in crow) == ends[k], (k, ends)


@pytest.mark.parametrize("seed", range(20))
def test_the_seeded_walk_holds_the_accountant_clauses(make, seed, monkeypatch):
    _walk(make, seed, enospc=seed >= 15, monkeypatch=monkeypatch)


# --- the process: a 120-byte model dir, a real socket, the closing row -------------------------------
def test_the_process_binds_its_control_under_tmp_and_serves_a_charge(tmp_path):
    topo = tmp_path / "topo.json"
    topo.write_text(json.dumps(TOPO))
    mdir = tmp_path / ("m" * 45) / ("n" * 45)
    assert len(str(mdir)) > 108
    cmd = [sys.executable, "-m", "tools.vcpu.accountant", "--manifest-out", str(mdir), "--cores", "4",
           "--topology", str(topo), "--real-cpus", str(RC)]  # fmt: skip
    p = subprocess.Popen(cmd, cwd=REPO, env={**os.environ, "PYTHONPATH": REPO}, preexec_fn=_default_signals)
    STARTED["procs"].append(p)
    try:
        manifest = mdir / "manifest.json"
        for _ in range(200):
            if manifest.exists() or p.poll() is not None:
                break
            subprocess.run(["sleep", "0.05"], check=False)
        mf = json.loads(manifest.read_text())
        STARTED["dirs"].append(os.path.dirname(mf["control"]))
        assert mf["control"].startswith("/tmp/") and len(mf["control"]) <= 100
        assert oct(manifest.stat().st_mode & 0o777) == "0o600"
        ctl = socket.socket(socket.AF_UNIX)
        ctl.settimeout(10)
        ctl.connect(mf["control"])
        ldir = tmp_path / "lst"
        os.makedirs(ldir)
        ctl.sendall(f"listen {ldir} {mf['nonce']}\n".encode())
        assert ctl.recv(100).decode() == f"ok 1 {mf['nonce']}\n"
        cwd = os.getcwd()
        pay = socket.socket(socket.AF_UNIX)
        pay.settimeout(10)
        try:
            os.chdir(ldir)
            pay.connect("vcpu.sock")
        finally:
            os.chdir(cwd)
        pay.sendall(f"charge cc1 e1.bst k1 1 {time.monotonic_ns()}\n".encode())
        vns = int(pay.recv(100).decode().split()[1])
        assert 0.2e9 <= vns < 0.3e9, vns
        pay.close()
        ctl.sendall(b"selftest 50\n")
        assert ctl.recv(100).decode().startswith("ok ")
        ctl.sendall(b"stop\n")
        assert ctl.recv(100).decode() == "ok\n"
        assert p.wait(timeout=10) == 0
        rows = [json.loads(ln) for ln in (mdir / "records.jsonl").read_text().splitlines()]
        assert rows[-1]["row"] == "closing" and rows[-1]["selftest_cpu_ns"] > 0
        (row,) = [r for r in rows if r["row"] == "charge"]
        assert row["start_lag_ms"] is not None and "done" in row
    finally:
        if p.poll() is None:
            p.terminate()
            p.wait(timeout=10)


# --- the breaker's findings on the merged head (round 226) --------------------------------------------
def _spawn(tmp_path, mdir, *extra, topo=TOPO, cores="4"):
    topology = tmp_path / "topo.json"
    topology.write_text(json.dumps(topo))
    cmd = [sys.executable, "-m", "tools.vcpu.accountant", "--manifest-out", str(mdir), "--cores", cores,
           "--topology", str(topology), *extra]  # fmt: skip
    proc = subprocess.Popen(
        cmd, cwd=REPO, env={**os.environ, "PYTHONPATH": REPO}, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        preexec_fn=_default_signals,
    )  # fmt: skip
    STARTED["procs"].append(proc)
    return proc


def _manifest(proc, mdir):
    for _ in range(200):
        if (mdir / "manifest.json").exists() or proc.poll() is not None:
            break
        time.sleep(0.05)
    manifest = json.loads((mdir / "manifest.json").read_text())
    STARTED["dirs"].append(os.path.dirname(manifest["control"]))
    return manifest


def test_a_second_meter_on_one_directory_is_refused_and_overwrites_nothing(make, tmp_path):
    first = make(4)
    before = {n: (first.dir / n).read_bytes() for n in ("manifest.json", "stat")}
    second = acc.Meter(first.dir, 8, TOPO, real_cpus=RC)
    with pytest.raises(OSError, match="another meter holds") as raised:
        second.start()
    assert raised.value.errno == errno.EBUSY
    assert (first.dir / "manifest.json").read_bytes() == before["manifest.json"]
    assert json.loads((first.dir / "manifest.json").read_text())["cores"] == 4
    first.close()
    successor = acc.Meter(first.dir, 8, TOPO, real_cpus=RC)
    successor.start()  # the lock left with the first meter
    STARTED["dirs"].append(successor.control_dir)
    successor.close()


def test_the_second_process_exits_two_naming_the_lock(tmp_path):
    mdir = tmp_path / "m"
    first = _spawn(tmp_path, mdir)
    try:
        manifest = _manifest(first, mdir)
        second = _spawn(tmp_path, mdir, cores="8")
        _, err = second.communicate(timeout=20)
        assert second.returncode == 2 and "another meter holds" in err, err
        assert json.loads((mdir / "manifest.json").read_text())["pid"] == manifest["pid"] == first.pid
    finally:
        first.terminate()
        first.communicate(timeout=20)


@pytest.mark.parametrize("number", [signal.SIGTERM, signal.SIGINT, signal.SIGHUP])
def test_a_signal_ends_the_meter_with_a_closing_row_and_no_socket(tmp_path, number):
    mdir = tmp_path / "m"
    proc = _spawn(tmp_path, mdir)
    try:
        manifest = _manifest(proc, mdir)
        assert os.path.exists(manifest["control"])
        proc.send_signal(number)
        proc.communicate(timeout=20)
        assert proc.returncode == 0
        rows = [json.loads(ln) for ln in (mdir / "records.jsonl").read_text().splitlines()]
        assert rows[-1]["row"] == "closing"
        assert not os.path.exists(manifest["control"]) and not os.path.exists(os.path.dirname(manifest["control"]))
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.communicate()


def test_real_cpus_beyond_the_affinity_is_refused_and_a_held_t_cap_beyond_the_host_too(tmp_path):
    usable = len(os.sched_getaffinity(0))
    with pytest.raises(ValueError, match="real_cpus"):
        acc.Meter(tmp_path / "a", 4, TOPO, real_cpus=usable + 1)
    with pytest.raises(ValueError, match="t_cap"):
        acc.Meter(tmp_path / "b", 4, TOPO, t_cap=(os.cpu_count() or usable) + 1)
    proc = _spawn(tmp_path, tmp_path / "c", "--real-cpus", "64", "--t-cap", "64")
    _, err = proc.communicate(timeout=20)
    assert proc.returncode == 2 and "real_cpus 64" in err, err
    assert not (tmp_path / "c" / "manifest.json").exists()


def test_t_never_passes_the_online_cpus_even_at_the_largest_t_cap_allowed(make):
    m = make(16, runnable=lambda t: 64, rc=RC, t_cap=os.cpu_count())
    advance(m, 0.5)
    assert m.state()["T"] == min(os.cpu_count(), 63)


@pytest.mark.parametrize("seconds", [-1, float("nan"), float("inf"), "3", True])
def test_a_topology_seconds_that_is_not_a_finite_non_negative_number_is_refused_naming_its_step(tmp_path, seconds):
    for where, topo in (
        ("element e9.bst cc1 key kx", {"steps": {"e9.bst": {"cc1": {"kx": seconds}}}}),
        ("defaults lto1", {"defaults": {"lto1": seconds}}),
        ("probe_s", {"probe_s": seconds}),
    ):
        with pytest.raises(ValueError, match=f"topology {where}: seconds"):
            acc.Meter(tmp_path / "m", 4, topo, real_cpus=RC)
    assert not (tmp_path / "m" / "manifest.json").exists()


def test_the_process_exits_two_on_a_negative_or_nan_topology_naming_it(tmp_path):
    for text in ('{"steps": {"e9.bst": {"cc1": {"kx": -1}}}}', '{"defaults": {"as": NaN}}'):
        topology = tmp_path / "t.json"
        topology.write_text(text)
        done = subprocess.run(
            [sys.executable, "-m", "tools.vcpu.accountant", "--manifest-out", str(tmp_path / "m"), "--cores", "4",
             "--topology", str(topology)],  # fmt: skip
            cwd=REPO, env={**os.environ, "PYTHONPATH": REPO}, capture_output=True, text=True, timeout=30,
        )  # fmt: skip
        assert done.returncode == 2 and "topology " in done.stderr and "is not a finite number" in done.stderr
        assert not (tmp_path / "m" / "manifest.json").exists()


def test_a_drop_unlinks_the_socket_so_the_same_directory_listens_again(make):
    m = make(4)
    assert (m.listen_dir / "vcpu.sock").exists()
    assert m.control(["drop", "1"]) == "ok 0"
    assert not (m.listen_dir / "vcpu.sock").exists()
    assert m.control(["listen", str(m.listen_dir), m.nonce]) == f"ok 2 {m.nonce}"
    assert m.control(["stop"]) == "ok"
    assert not (m.listen_dir / "vcpu.sock").exists()


def test_a_listen_dir_with_a_space_or_a_percent_travels_escaped(make, tmp_path):
    m = make(4)
    for name in ("my proj", "50%25 off", "tab\there"):
        odd = tmp_path / name / "model"
        os.makedirs(odd)
        reply = m.control(f"listen {quote(str(odd), safe='/')} {m.nonce}".split(" "))
        assert reply.startswith("ok "), (name, reply)
        assert (odd / "vcpu.sock").exists()
    assert m.control(f"listen {tmp_path}/a b {m.nonce}".split(" ")) == "err cmd"  # unescaped: four fields
    for lid in list(m.listeners):
        m.control(["drop", str(lid)])
    assert m.control(["mark", quote("a label")]) == "ok"
    assert [
        r["label"] for r in map(json.loads, (m.dir / "records.jsonl").read_text().splitlines()) if r["row"] == "mark"
    ] == ["a label"]


# --- the breaker's second pass on 259207504 ----------------------------------------------------------
@pytest.mark.parametrize("ignored", [signal.SIGINT, signal.SIGHUP])
def test_a_signal_the_parent_left_ignored_does_not_stop_the_meter(tmp_path, ignored):
    mdir = tmp_path / "m"
    topology = tmp_path / "topo.json"
    topology.write_text(json.dumps(TOPO))
    cmd = [sys.executable, "-m", "tools.vcpu.accountant", "--manifest-out", str(mdir), "--cores", "4", "--topology", str(topology)]  # fmt: skip
    proc = subprocess.Popen(
        cmd, cwd=REPO, env={**os.environ, "PYTHONPATH": REPO}, stderr=subprocess.PIPE,
        preexec_fn=lambda: signal.signal(ignored, signal.SIG_IGN),
    )  # fmt: skip
    STARTED["procs"].append(proc)
    try:
        _manifest(proc, mdir)
        proc.send_signal(ignored)
        time.sleep(0.5)
        assert proc.poll() is None, "an inherited SIG_IGN was overridden"
        proc.terminate()  # TERM is always the meter's stop
        proc.communicate(timeout=20)
        assert proc.returncode == 0
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.communicate()


@pytest.mark.parametrize("number", [signal.SIGTERM, signal.SIGINT, signal.SIGHUP])
def test_a_signal_between_start_and_serve_still_closes_and_cleans(tmp_path, number):
    mdir = tmp_path / "m"
    topology = tmp_path / "topo.json"
    topology.write_text(json.dumps(TOPO))
    code = """
import sys, time
from tools.vcpu import accountant as a
real = a.Meter.start
def start(self):
    real(self)
    open(self.model_dir + "/started", "w").close()
    time.sleep(1.5)
a.Meter.start = start
sys.exit(a.main(["--manifest-out", MDIR, "--cores", "4", "--topology", TOPO]))
""".replace("MDIR", repr(str(mdir))).replace("TOPO", repr(str(topology)))
    proc = subprocess.Popen([sys.executable, "-c", code], cwd=REPO, env={**os.environ, "PYTHONPATH": REPO}, stderr=subprocess.PIPE, preexec_fn=_default_signals)  # fmt: skip
    STARTED["procs"].append(proc)
    try:
        for _ in range(200):
            if (mdir / "started").exists() or proc.poll() is not None:
                break
            time.sleep(0.05)
        manifest = json.loads((mdir / "manifest.json").read_text())
        STARTED["dirs"].append(os.path.dirname(manifest["control"]))
        assert os.path.exists(manifest["control"])
        proc.send_signal(number)
        proc.communicate(timeout=20)
        assert proc.returncode == 0
        assert [json.loads(ln)["row"] for ln in (mdir / "records.jsonl").read_text().splitlines()][-1] == "closing"
        assert not os.path.exists(os.path.dirname(manifest["control"]))
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.communicate()


def test_a_drop_leaves_a_successors_socket_in_the_directory(make):
    m = make(4)
    os.unlink(m.listen_dir / "vcpu.sock")  # the scratch's cleanup, or another client's
    assert m.control(["listen", str(m.listen_dir), m.nonce]) == f"ok 2 {m.nonce}"
    assert m.control(["drop", "1"]) == "ok 0"
    probe = socket.socket(socket.AF_UNIX)
    cwd = os.getcwd()
    try:
        os.chdir(m.listen_dir)
        probe.connect("vcpu.sock")  # listener 2 is still live at its own name
    finally:
        os.chdir(cwd)
        probe.close()
    assert m.control(["drop", "2"]) == "ok 0" and not (m.listen_dir / "vcpu.sock").exists()


def test_a_huge_integer_seconds_is_refused_not_an_overflow(tmp_path):
    with pytest.raises(ValueError, match="topology element e9.bst cc1 key kx: seconds"):
        acc.Meter(tmp_path / "m", 4, {"steps": {"e9.bst": {"cc1": {"kx": 10**400}}}}, real_cpus=RC)


@pytest.mark.parametrize("sigma", [float("nan"), float("inf"), -0.5])
def test_a_jitter_that_is_not_a_finite_non_negative_number_is_refused(tmp_path, sigma):
    with pytest.raises(ValueError, match="jitter"):
        acc.Meter(tmp_path / "m", 4, TOPO, jitter_sigma=sigma, real_cpus=RC)
    proc = _spawn(tmp_path, tmp_path / "p", "--jitter", str(sigma))
    _, err = proc.communicate(timeout=20)
    assert proc.returncode == 2 and "jitter" in err, err


def test_a_short_write_is_finished_not_torn(make, monkeypatch):
    m = make(4)
    real = os.write
    monkeypatch.setattr(acc.os, "write", lambda fd, data: real(fd, data[:7]))
    m.control(["drop", "1"])  # a mark needs no live listener
    for label in ("a", "b"):
        m.control(["mark", label])
    monkeypatch.undo()
    rows = [json.loads(ln) for ln in (m.dir / "records.jsonl").read_text().splitlines()]  # every line whole
    assert [r["label"] for r in rows if r["row"] == "mark"] == ["a", "b"]


def test_a_failing_record_file_ends_nonzero_with_the_closing_row_on_stderr(make, capsys):
    m = make(4)
    os.close(m.rec_fd)
    m.rec_fd = os.open("/dev/full", os.O_WRONLY)
    m.control(["drop", "1"])
    m.control(["mark", "x"])
    m.stopping = True
    assert m.serve() == 1
    err = capsys.readouterr().err
    assert json.loads(err.strip().splitlines()[-1])["row"] == "closing"
    assert m.row_failed


def test_a_fifo_at_meter_lock_is_refused_not_waited_on(tmp_path):
    mdir = tmp_path / "m"
    mdir.mkdir()
    os.mkfifo(mdir / "meter.lock")
    proc = _spawn(tmp_path, mdir)
    try:
        _, err = proc.communicate(timeout=20)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.communicate()
        pytest.fail("the meter blocked opening a FIFO")
    assert proc.returncode == 2 and "cannot be the meter's lock" in err, err


@pytest.mark.parametrize("cores", [0, -3, 2.5])
def test_cores_that_is_not_a_positive_integer_is_refused(tmp_path, cores):
    with pytest.raises(ValueError, match="cores"):
        acc.Meter(tmp_path / "m", cores, TOPO, real_cpus=RC)


def test_a_meter_that_fails_in_its_loop_still_removes_its_socket_directory_and_lock(tmp_path):
    def boom(_t=None):
        raise RuntimeError("runnable failed")

    meter = acc.Meter(tmp_path / "m", 4, TOPO, real_cpus=RC, runnable=boom)
    meter.start()
    STARTED["dirs"].append(meter.control_dir)
    with pytest.raises(RuntimeError, match="runnable failed"):
        meter.serve()
    assert not os.path.exists(meter.control_dir) and meter.lock_fd is None
    again = acc.Meter(tmp_path / "m", 4, TOPO, real_cpus=RC)  # a new meter takes the lock at once
    again.start()
    STARTED["dirs"].append(again.control_dir)
    again.close()


# --- the breaker's third pass (round 226) ------------------------------------------------------------
@pytest.mark.parametrize("buffered", [True, False], ids=["buffered", "unbuffered"])
@pytest.mark.parametrize("stderr", ["full", "pipe"])
def test_a_full_disk_and_a_dead_stderr_still_remove_the_control_directory(tmp_path, stderr, buffered):
    mdir = tmp_path / "m"
    mdir.mkdir()
    os.symlink("/dev/full", mdir / "records.jsonl")
    topology = tmp_path / "topo.json"
    topology.write_text(json.dumps(TOPO))
    env = {k: v for k, v in os.environ.items() if k != "PYTHONUNBUFFERED"} | {"PYTHONPATH": REPO}
    if not buffered:
        env["PYTHONUNBUFFERED"] = "1"
    if stderr == "full":
        sink = os.open("/dev/full", os.O_WRONLY)
    else:
        read, sink = os.pipe()
        os.close(read)
    try:
        proc = subprocess.Popen(
            [sys.executable, "-m", "tools.vcpu.accountant", "--manifest-out", str(mdir), "--cores", "4",
             "--topology", str(topology)],
            cwd=REPO, env=env, stdout=subprocess.DEVNULL, stderr=sink,
            preexec_fn=_default_signals,
        )  # fmt: skip
    finally:
        os.close(sink)
    STARTED["procs"].append(proc)
    control = os.path.dirname(_manifest(proc, mdir)["control"])
    proc.terminate()
    proc.wait(20)
    assert not os.path.exists(control), f"the meter left its control directory {control} (exit {proc.returncode})"
    assert proc.returncode != 120, (
        "exit 120: the interpreter's exit flush of a buffered stderr failed after main returned"
    )
    assert proc.returncode == 1, proc.returncode


def test_a_start_that_fails_after_its_control_directory_removes_it(tmp_path):
    mdir = tmp_path / "m"
    (mdir / "records.jsonl").mkdir(parents=True)
    topology = tmp_path / "topo.json"
    topology.write_text(json.dumps(TOPO))
    code = """
import sys, tempfile
from tools.vcpu import accountant as a
real = tempfile.mkdtemp
def mkdtemp(*args, **kwargs):
    made = real(*args, **kwargs)
    print(made, flush=True)
    return made
a.tempfile.mkdtemp = mkdtemp
sys.exit(a.main(["--manifest-out", MDIR, "--cores", "4", "--topology", TOPO]))
""".replace("MDIR", repr(str(mdir))).replace("TOPO", repr(str(topology)))
    proc = subprocess.Popen([sys.executable, "-c", code], cwd=REPO, env={**os.environ, "PYTHONPATH": REPO}, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)  # fmt: skip
    STARTED["procs"].append(proc)
    out, err = proc.communicate(timeout=20)
    made = out.split()
    STARTED["dirs"].extend(made)
    assert proc.returncode == 2 and "directory" in err, (proc.returncode, err)
    assert len(made) == 1 and not os.path.exists(made[0]), made


def test_the_largest_jitter_accepted_cannot_overflow_and_one_past_it_exits_two(tmp_path, monkeypatch):
    worst = type("Digest", (), {"digest": lambda self: bytes(32)})()  # u1 and u2 at their least: |gauss| largest
    monkeypatch.setattr(acc.hashlib, "sha256", lambda data: worst)
    assert math.isfinite(acc.jitter(7, acc.JITTER_MAX, "cc1", "e1.bst", "k0"))
    monkeypatch.undo()
    acc.check_options(4, TOPO, acc.JITTER_MAX, None, None)
    with pytest.raises(ValueError, match="jitter"):
        acc.Meter(tmp_path / "m", 4, TOPO, jitter_sigma=acc.JITTER_MAX + 0.5, real_cpus=RC)
    proc = _spawn(tmp_path, tmp_path / "p", "--jitter", "1000")
    _, err = proc.communicate(timeout=20)
    assert proc.returncode == 2 and "jitter" in err, err
