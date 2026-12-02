"""UX-1510: the pool's real actors - `PoolController` (tick, audit), `Broker`, `AdmissionBroker` and
`PoolShutdown` - on their own threads, one at a time, each parked before every os.read, os.write,
FIONREAD, ledger append, kill, namespace walk, poll, Event.wait and Thread.join it reaches. A seeded
`Random` or a script picks the next actor and the fault at its site; a model of `_common.sh`'s
client (take, acquire row, release row, give back - killable between any two) and of a sandbox
(admission, exit marker) is the rest of the world. 0 production lines: `monkeypatch` on `pool`'s
globals and `_jsonl.open`. Time is virtual; a 5 s wall watchdog per handoff names the site.

V vault, P proxies (FIONREAD outside the seam), H held by live clients and sandboxes, U unsent, D
drained debt, O dead clients' tokens no refund has landed for yet, X dead clients' tokens no
acquire row or proxy covers, M - S client-minted tokens not yet caught as surplus. Checked:
  every step   V <= pool <= ceiling - 1;  V + P + H <= pool + M - S;  S <= M;  per unit, refunds <=
               losses, each into its holder's own proxy or the vault
  quiescent    V + P + H + U + D + O + X == pool + M - S;  each proxy within its grant
  final row    balanced -> V == pool;  False -> pool - V <= debt + lent + outstanding + X;
               None -> a reason;  after one that counts no token moves;  no I/O on a closed fd
"""

import builtins
import errno
import fcntl
import functools
import json
import os
import random
import sys
import termios
import threading
import time
import types

from tools.jobserver import _jsonl, pool

HOST_NS = "pid:[4026531836]"
WATCHDOG_S = 5.0
FAULT_P, JOIN_TIMEOUT_P = 0.05, 0.1
FAULTS = {
    "write": ("EIO", "ENOSPC", "short", "EAGAIN", "EINTR"),
    "read": ("EIO", "short"),  # EAGAIN on a read says empty: never injected over bytes still there
    "ioctl": ("EIO",),
    "append": ("ENOSPC",),
    "members": ("partial",),
}
_ERRORS = {
    "EIO": (OSError, errno.EIO),
    "ENOSPC": (OSError, errno.ENOSPC),
    "EAGAIN": (BlockingIOError, errno.EAGAIN),
    "EINTR": (InterruptedError, errno.EINTR),
}
_WAKES = {"controller": 4, "audit": 1}  # ticks a second; the brokers' 10 is the default
_QUIET = ("start", "wait", "join")  # sites between steps: no token is in a local variable there
_NAMES = {
    "PoolController._run": "controller",
    "PoolController._run_audit": "audit",
    "AdmissionBroker._run": "admission",
}


class Stall(AssertionError):
    pass


class Violation(AssertionError):
    pass


def _raise(fault):
    kind, code = _ERRORS[fault]
    raise kind(code, f"injected {fault}")


class _Module(types.ModuleType):
    def __init__(self, real, **over):
        super().__init__(real.__name__)
        self.__dict__.update(over)
        self._real = real

    def __getattr__(self, name):
        return getattr(self._real, name)


class Actor:
    def __init__(self, name):
        self.name, self.site, self.where, self.info = name, None, "", {}
        self.fault, self.done, self.started = None, False, False
        self.go = threading.Event()


class HarnessThread(threading.Thread):
    def __init__(self, *args, harness, name=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.harness = harness
        target = kwargs.get("target")
        qual = getattr(target, "__qualname__", "") if target else ""
        self.actor = harness._new_actor(name or _NAMES.get(qual) or qual.split(".")[0].lower())

    def start(self):
        self.harness._back.clear()
        super().start()
        self.harness._wait_back(self.actor)

    def run(self):
        harness = self.harness
        harness._by_ident[threading.get_ident()] = self.actor
        self.actor.started = True
        harness._park("start", sys._getframe(0))
        try:
            super().run()
        except BaseException as exc:  # a harness defect: reported, never swallowed
            harness.violations.append(f"{self.actor.name} raised {exc!r}")
        finally:
            self.actor.done, self.actor.site = True, None
            harness._back.set()

    def join(self, timeout=None):
        if self.harness._me() is None:
            return super().join(timeout)
        self.harness._park("join", sys._getframe(1), target=self.actor)
        return None

    def is_alive(self):
        return self.actor.started and not self.actor.done


class VirtualEvent:
    def __init__(self, harness):
        self.harness, self.flag = harness, False

    def set(self):
        self.flag = True

    def is_set(self):
        return self.flag

    def wait(self, timeout=None):
        self.harness._park("wait", sys._getframe(1))
        self.harness.clock += timeout or 0.0
        return self.flag


class Client:
    def __init__(self, cid, pid, inv, pidns, element, sandbox, fifo, unit):
        self.id, self.pid, self.inv, self.pidns, self.element = cid, pid, inv, pidns, element
        self.sandbox, self.fifo, self.unit = sandbox, fifo, unit
        self.state, self.held, self.acquired, self.released = "new", 0, 0, False

    @property
    def key(self):
        return (self.pid, self.inv, self.pidns)

    @property
    def alive(self):
        return self.state != "dead"


class Sandbox:
    def __init__(self, element, idx):
        self.element, self.inv, self.ns = element, 1000 + idx, f"pid:[{4026532000 + idx}]"
        self.state, self.token, self.next_pid, self.tries = "idle", 0, 5, 0


class Harness:
    def __init__(
        self, tmp_path, monkeypatch, seed=None, solo=False, elements=None, ceiling=10, admission=True, unproxied=()
    ):
        self.rng = random.Random(seed) if seed is not None else None
        self.cpu_rng = random.Random(f"cpu-{seed}")
        self.tmp, self.solo, self.ceiling = tmp_path, solo, ceiling
        self.elements = tuple(elements or tuple(f"{name}.bst" for name in "abcdefghijklmnop"))
        self.proxied = [e for e in self.elements if e not in unproxied]  # the rest bind the vault itself
        self.clock, self.trace, self.judged = 1000.0, [], {"quiescent": 0, "final": 0}
        self._back, self._by_ident, self.actors = threading.Event(), {}, {}
        self.violations, self.sites, self.closed, self.final, self.after_close = [], set(), set(), None, False
        self.loss, self.refund, self.x_lost, self.minted, self.minted_in = {}, {}, 0, 0, {}
        self.clients, self.by_key, self.next_host, self.pid_map = [], {}, 3000, {}
        self.sandboxes = {e: Sandbox(e, i) for i, e in enumerate(self.elements)}
        self.busy, self.total, self.cpu_script = 0, 0, []  # busy cores / capacity, one per tick
        self._patch(monkeypatch)
        self._build(admission and not solo)

    # -- the seam -------------------------------------------------------------------------------

    def _patch(self, mp):
        thread = functools.partial(HarnessThread, harness=self)
        mp.setattr(
            pool,
            "os",
            _Module(
                os,
                read=self._read,
                write=self._write,
                close=self._close,
                kill=self._kill,
                readlink=self._readlink,
                listdir=self._listdir,
            ),
        )
        mp.setattr(pool, "fcntl", _Module(fcntl, ioctl=self._ioctl))
        mp.setattr(pool, "threading", _Module(threading, Thread=thread, Event=lambda: VirtualEvent(self)))
        mp.setattr(pool, "time", _Module(time, monotonic=lambda: self.clock, time=lambda: self.clock))
        mp.setattr(
            pool,
            "select",
            _Module(pool.select, poll=lambda: types.SimpleNamespace(register=lambda *_: None, poll=self._poll)),
        )
        mp.setattr(pool, "_pid_namespace_members", self._members)
        mp.setattr(pool, "cpu_sampler", self._cpu)
        mp.setattr(pool, "pid_to_element_reader", lambda _path: dict(self.pid_map))
        mp.setattr(pool, "open", self._open, raising=False)
        mp.setattr(_jsonl, "open", self._open, raising=False)

    def _me(self):
        return self._by_ident.get(threading.get_ident())

    def _site(self, frame):
        if frame.f_code.co_filename == pool.__file__:
            self.sites.add((frame.f_code.co_name, frame.f_lineno))

    def _park(self, kind, frame, **info):
        actor = self._me()
        if actor is None:
            return None
        actor.site, actor.where, actor.info = kind, f"{frame.f_code.co_name}:{frame.f_lineno}", info
        self._back.set()
        actor.go.wait()
        actor.go.clear()
        fault, actor.fault = actor.fault, None
        return fault

    def _wait_back(self, actor):
        if not self._back.wait(WATCHDOG_S):
            raise Stall(f"{actor.name} stalled after {actor.site} at {actor.where}: {self.trace[-12:]}")

    def _io(self, fd, op, frame):
        if fd in self.closed:
            self.violations.append(f"{op} on fd {fd} after close, at {frame.f_code.co_name}:{frame.f_lineno}")

    def _moved(self, fd, n, frame):
        if self.final is not None and fd in self.pool_fds:
            self.violations.append(
                f"{n} token(s) moved on fd {fd} after the final row, at {frame.f_code.co_name}:{frame.f_lineno}"
            )

    def _read(self, fd, n):
        frame = sys._getframe(1)
        self._site(frame)
        fault = self._park("read", frame, fd=fd)
        self._io(fd, "read", frame)
        if fault == "short":
            n = 1
        elif fault:
            _raise(fault)
        data = os.read(fd, n)
        if data:
            self._moved(fd, len(data), frame)
        return data

    def _write(self, fd, data):
        frame = sys._getframe(1)
        self._site(frame)
        fault = self._park("write", frame, fd=fd)
        self._io(fd, "write", frame)
        if fault == "short":
            data = data[: max(1, len(data) // 2)]
        elif fault:
            _raise(fault)
        landed = os.write(fd, data)
        if landed:
            self._moved(fd, landed, frame)
            self._refunded(frame.f_back, fd, landed)
        return landed

    def _refunded(self, caller, fd, landed):
        """A landed write whose caller re-mints a dead client's tokens, booked to that client's unit."""
        name, local = caller.f_code.co_name, caller.f_locals
        if name in ("audit_leaks", "_audit_wrapper_leaks"):
            client = self.by_key.get(local.get("key"))
            if client is None:
                self.violations.append(f"{name} refunded {landed} to {local.get('key')}, a key no client wrote")
                return
            unit = client.unit
            into = self.proxy_of.get(fd)
            if into is not None and client.fifo != fd:
                self.violations.append(f"{name} refunded {client.key} of {client.sandbox} into {into}'s proxy")
        elif name == "_repay" and local.get("cause") == "sandbox_exit":
            unit = ("E", local["element"])
        else:
            return
        self.refund[unit] = self.refund.get(unit, 0) + landed
        if self.refund[unit] > self.loss.get(unit, 0):
            self.violations.append(
                f"{name} refunded {self.refund[unit]} for {unit}, which lost {self.loss.get(unit, 0)}"
            )

    def _close(self, fd):
        if fd in self.pool_fds:
            if fd in self.closed:
                self.violations.append(f"fd {fd} closed twice")
            self.closed.add(fd)
        return os.close(fd)

    def _ioctl(self, fd, request, *args):
        if request != termios.FIONREAD:
            return fcntl.ioctl(fd, request, *args)
        frame = sys._getframe(1)
        self._site(frame)
        fault = self._park("ioctl", frame, fd=fd)
        self._io(fd, "FIONREAD", frame)
        if fault:
            _raise(fault)
        return fcntl.ioctl(fd, request, *args)

    def _kill(self, pid, sig):
        self._park("kill", sys._getframe(1), pid=pid)
        if sig != 0 or pid not in self._host_pids():
            raise ProcessLookupError(errno.ESRCH, "no such process")

    def _readlink(self, path, *args, **kwargs):
        return HOST_NS if path == "/proc/self/ns/pid" else os.readlink(path, *args, **kwargs)

    def _listdir(self, path="."):
        return sorted(os.listdir(path))

    def _poll(self, timeout_ms=None):
        self._park("poll", sys._getframe(1))
        self.clock += (timeout_ms or 0) / 1000
        return []

    def _open(self, path, mode="r", *args, **kwargs):
        frame = sys._getframe(1)
        self._site(frame)
        if str(path).startswith("/proc/"):
            raise FileNotFoundError(errno.ENOENT, "the virtual process table has no /proc", str(path))
        if "a" in mode and frame.f_code.co_name == "_append_row":
            row = frame.f_locals.get("row") or {}
            if self._park("append", frame, event=row.get("event"), source=row.get("source")):
                _raise("ENOSPC")
            if row.get("event") == "final":
                self._judge_final(row)
        return builtins.open(path, mode, *args, **kwargs)

    def _members(self, proc="/proc"):
        fault = self._park("members", sys._getframe(1))
        table, unknown = {}, set()
        for box in self.sandboxes.values():
            if box.state == "running":
                table[box.ns] = {1} | {c.pid for c in self.clients if c.alive and c.sandbox == box.element}
        if fault == "partial":
            for box in sorted(self.sandboxes.values(), key=lambda b: b.element):
                live = sorted(c.pid for c in self.clients if c.alive and c.sandbox == box.element)
                if box.state == "running" and live:
                    table[box.ns].discard(live[-1])  # its status unreadable: the namespace is not vouched for
                    unknown.add(box.ns)
                    break
        return table, unknown

    def _cpu(self):
        self.busy += int(100 * self.cpu_script.pop(0) if self.cpu_script else 130 * self.cpu_rng.random())
        self.total += 100
        return {"cpu_busy_jiffies": self.busy, "cpu_total_jiffies": self.total, "cores": self.ceiling}

    def _new_actor(self, name):
        while name in self.actors:
            name += "'"
        self.actors[name] = actor = Actor(name)
        return actor

    def _host_pids(self):
        boxes = {b.inv for b in self.sandboxes.values() if b.state == "running"}
        return boxes | {c.pid for c in self.clients if c.alive and c.sandbox is None}

    # -- the pool -------------------------------------------------------------------------------

    def _build(self, admission):
        tmp, elements = self.tmp, self.elements
        _path, self.vault, _ = pool.open_jobserver(self.ceiling, str(tmp))
        psi = tmp / "psi"
        psi.write_text("some avg10=0.00 avg60=0.00 avg300=0.00 total=0\n")
        self.ledger, self.decisions = str(tmp / "ledger.jsonl"), str(tmp / "decisions.jsonl")
        plan = {e: 10 * i for i, e in enumerate(elements)}
        self.proxies, self.adm, self.broker, self.admission = {}, {}, None, None
        paths = {"cpu": str(psi), "memory": str(psi), "broker_owns_audit": not self.solo}
        self.controller = pool.PoolController(self.vault, self.ceiling, self.ceiling, self.ledger, paths)
        if not self.solo:
            self.proxies = pool.create_jobserver_proxies(str(tmp / "px"), dict.fromkeys(self.proxied, "make"))
            scratch = {"decisions": self.decisions, "proxies_dir": str(tmp / "px"), "raw_log_path": "virtual"}
            self.broker = pool.Broker(self.vault, self.proxies, plan, self.ledger, scratch)
        if admission:
            self.adm = pool.create_jobserver_proxies(str(tmp / "adm"), dict.fromkeys(self.proxied, "make"))
            self.requests = str(tmp / "adm" / "requests.jsonl")
            self.admission = pool.AdmissionBroker(self.vault, self.adm, plan, self.requests, self.ledger)
        self.proxy_of = {fd: e for e, fd in self.proxies.items()}
        self.pool_fds = {self.vault, *self.proxies.values(), *self.adm.values()}
        for worker in (self.controller, self.broker, self.admission):
            if worker is not None:
                worker.start()

    # -- the scheduler --------------------------------------------------------------------------

    def resume(self, name, fault=None):
        actor = self.actors[name]
        if actor.done or actor.site is None:
            raise Stall(f"{name} is not parked")
        if actor.site == "join" and not actor.info["target"].done and fault != "timeout":
            raise Stall(f"{name} joins {actor.info['target'].name}, still running, with no timeout")
        self.trace.append((name, actor.site, actor.where, fault))
        self.clock += 0.001
        self._back.clear()
        actor.fault = fault
        actor.go.set()
        self._wait_back(actor)
        self.check()

    def run_to(self, name, site, where="", fault=None):
        """Resume `name` until it parks at `site` in a function starting `where`; `fault` lands there."""
        for _ in range(400):
            self.resume(name)
            actor = self.actors[name]
            if actor.done or (actor.site == site and actor.where.startswith(where)):
                break
        else:
            raise Stall(f"{name} never reached {site} {where}")
        if fault:
            self.resume(name, fault)

    def tick(self, name):
        self.run_to(name, "wait")

    def finish(self, name):
        while not self.actors[name].done:
            actor = self.actors[name]
            if actor.site == "join" and not actor.info["target"].done:
                self.finish(actor.info["target"].name)
            else:
                self.resume(name)

    def _runnable(self):
        return [a for a in self.actors.values() if not a.done and a.site is not None]

    def step(self, world=True):
        """One seeded step: a world event, or the next site of an actor and its fault."""
        rng = self.rng
        if world and rng.random() < 0.4 and self._world_step():
            return
        if rng.random() < 0.1:
            return self.settle()
        last = self.actors.get(self.trace[-1][0]) if self.trace else None
        busy = last is not None and not last.done and last.site not in _QUIET and rng.random() < 0.6
        runnable = self._runnable()
        weights = [_WAKES.get(a.name, 10) if a.site == "wait" else 10 for a in runnable]
        actor = last if busy else rng.choices(runnable, weights)[0]  # a tick mid-way mostly runs on
        if actor.site == "join" and not actor.info["target"].done:
            if rng.random() >= JOIN_TIMEOUT_P:
                actor = actor.info["target"]
                while actor.site == "join" and not actor.info["target"].done:
                    actor = actor.info["target"]
            else:
                return self.resume(actor.name, "timeout")
        kinds = FAULTS.get(actor.site)
        fault = rng.choice(kinds) if kinds and rng.random() < FAULT_P else None
        self.resume(actor.name, fault)

    def settle(self):
        """Every actor mid-tick runs on, under the same faults, to a quiet site: the sum is checked there."""
        for actor in sorted(self.actors.values(), key=lambda a: a.name):
            for _ in range(400):
                if actor.done or actor.site in _QUIET:
                    break
                kinds = FAULTS.get(actor.site)
                self.resume(actor.name, self.rng.choice(kinds) if kinds and self.rng.random() < FAULT_P else None)

    # -- the invariant --------------------------------------------------------------------------

    def count(self, fd):
        buf = bytearray(4)
        fcntl.ioctl(fd, termios.FIONREAD, buf, True)
        return int.from_bytes(buf, sys.byteorder)

    def held(self):
        return sum(c.held for c in self.clients if c.alive) + sum(b.token for b in self.sandboxes.values())

    def quiescent(self):
        return all(a.done or a.site in _QUIET for a in self.actors.values())

    def check(self):
        if self.violations:
            raise Violation(f"{self.violations[0]}; last steps {self.trace[-12:]}")
        if self.after_close:
            return
        books = self.books()
        v, total, pool_n, mints = books["V"], books["V"] + books["P"] + books["H"], self.controller.pool, books["MS"]
        if not v <= pool_n <= self.ceiling - 1:
            raise Violation(f"V {v}, pool {pool_n}, ceiling {self.ceiling}; last steps {self.trace[-12:]}")
        if total > pool_n + mints:
            raise Violation(f"V + P + H = {total} > pool {pool_n} + {mints} minted; last steps {self.trace[-12:]}")
        if mints < 0:
            raise Violation(
                f"surplus {self.minted - mints} > the {self.minted} clients minted; last {self.trace[-12:]}"
            )
        if not self.quiescent():
            return
        self.judged["quiescent"] += 1
        whole = total + books["U"] + books["D"] + books["O"] + books["X"]
        if whole != pool_n + mints:
            raise Violation(f"books {books} sum to {whole}, pool {pool_n}; last steps {self.trace[-12:]}")
        for element, fd in self.proxies.items():
            lent = self.broker.granted[element] + self.broker.debt.get(element, {}).get("undrained", 0)
            out = self.count(fd) + sum(c.held for c in self.clients if c.alive and c.fifo == fd)
            if out > lent + self.minted_in.get(element, 0):
                raise Violation(f"{element}'s proxy and holders have {out}, lent {lent}; last {self.trace[-12:]}")

    def books(self):
        workers = [w for w in (self.broker, self.admission) if w is not None]
        owed = sum(self.loss.values()) - sum(self.refund.values())
        surplus = self.broker.surplus if self.broker else 0
        drained = sum(d.get("drain_back", 0) for d in self.broker.debt.values()) if self.broker else 0
        return {
            "V": self.count(self.vault),
            "P": sum(self.count(fd) for fd in (*self.proxies.values(), *self.adm.values())),
            "H": self.held(),
            "U": sum(w.unsent for w in workers),
            "D": drained,
            "O": owed,
            "X": self.x_lost,
            "MS": self.minted - surplus,
        }

    def _judge_final(self, row):
        """At the append: the row's verdict against the real vault and the controller's real pool."""
        vault, pool_n, verdict = self.count(self.vault), self.controller.pool, row.get("balanced")
        named = sum(row.get(k) or 0 for k in ("debt", "lent", "outstanding"))
        self.judged["final"] += 1
        if verdict is True and vault != pool_n:
            self.violations.append(f"a {row['source']} final row says balanced, vault {vault}, pool {pool_n}")
        elif verdict is False and pool_n - vault > named + self.x_lost:
            self.violations.append(f"a {row['source']} final row names {named} of a {pool_n - vault} shortfall")
        elif verdict is None and not row.get("unknown"):
            self.violations.append(f"a {row['source']} final row withholds its verdict and names no reason")
        if verdict is not None:
            self.final = row

    # -- the world: sandboxes and `_common.sh`'s client -----------------------------------------

    def _append(self, path, row):
        with builtins.open(path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(row) + "\n")

    def start_sandbox(self, element):
        box = self.sandboxes[element]
        box.state = "admitting"
        if element in self.adm:  # the shim asks only through a FIFO the tracer made
            self._append(self.requests, {"element": element, "pid": box.inv, "t": self.clock})

    def admit(self, element, via="proxy", max_jobs=4):
        """Its admission token from its own proxy or the vault - or, `via=None`, a sandbox with no admission pool."""
        box = self.sandboxes[element]
        if via is not None:
            if not self._take(self.adm[element] if via == "proxy" else self.vault, 1):
                return False
            box.token = 1
        box.state = "running"
        if self.broker is not None:
            self._append(self.decisions, {"element": element, "decision": "jobserver", "max_jobs": max_jobs})
        return True

    def spawn(self, element=None, tagged=True, nspid=True):
        """A wrapper process: in `element`'s sandbox (its own pid namespace) or, with None, on the host."""
        if element is None:
            self.next_host += 1
            pid, inv, pidns, tag, fifo = self.next_host, "", HOST_NS, "", self.vault
        else:
            box = self.sandboxes[element]
            pid, box.next_pid = box.next_pid, box.next_pid + 1
            inv, pidns, tag = str(box.inv), box.ns if nspid else "", element if tagged else ""
            fifo = self.proxies.get(element, self.vault)  # a sandbox binds its proxy, or the vault with none
            self.pid_map[pid] = element  # the trace's map keeps the latest sandbox with this pid
        cid = len(self.clients)
        unit = ("E", element) if fifo in self.proxy_of else ("c", cid)
        client = Client(cid, pid, inv, pidns, tag, element, fifo, unit)
        self.clients.append(client)
        self.by_key[client.key] = client
        return client

    def _take(self, fd, cap):
        try:
            return len(os.read(fd, cap))
        except BlockingIOError:
            return 0

    def take(self, client, cap=3):
        client.held = self._take(client.fifo, cap)
        client.state = "took" if client.held else "dead"

    def acquire(self, client, refuse=False):
        client.acquired = 2 if refuse else 1
        if not refuse:
            self._append(self.ledger, self._row(client, "acquire"))
        client.state = "acquired"

    def release(self, client, refuse=False):
        """`bga_release`: the row first; a refused row leaves the tokens to the audit, never returned."""
        if client.acquired == 1:
            client.released = not refuse
            if refuse:
                return self._die(client)
            self._append(self.ledger, self._row(client, "release"))
        client.state = "released"

    def give_back(self, client, fail=False, mint=False):
        if fail:
            return self._die(client)
        extra = 1 if mint else 0
        os.write(client.fifo, b"+" * (client.held + extra))
        if extra:
            self.minted += 1
            self.minted_in[client.sandbox] = self.minted_in.get(client.sandbox, 0) + 1
        client.held, client.state = 0, "dead"

    def kill(self, client):
        self._die(client)

    def _die(self, client):
        if client.held:
            covered = client.unit[0] == "E" or (client.acquired == 1 and not client.released)
            if covered:
                self.loss[client.unit] = self.loss.get(client.unit, 0) + client.held
            else:
                self.x_lost += client.held
        client.held, client.state = 0, "dead"

    def _row(self, client, event):
        return {
            "event": event,
            "tool": "make",
            "pid": client.pid,
            "tokens": client.held,
            "t": self.clock,
            "inv": client.inv,
            "pidns": client.pidns,
            "element": client.element,
        }

    def exit_sandbox(self, element):
        """Its processes die with it, its admission token goes home, then its `.done` marker."""
        box = self.sandboxes[element]
        for client in self.clients:
            if client.sandbox == element:
                self._die(client)
        if box.token:
            os.write(self.vault, b"+")
        box.state, box.token = "exited", 0
        if element in self.proxies:
            (self.tmp / "px" / f"{element}.done").touch()

    def _world_step(self):
        rng, events = self.rng, []
        running = [b for b in self.sandboxes.values() if b.state in ("admitting", "running")]
        for box in self.sandboxes.values():
            if box.state == "idle" and len(running) < 4:
                events.append((self.start_sandbox, box.element))
            elif box.state == "admitting":
                box.tries += 1  # the shim's 5 s grant wait is 50 broker ticks: fallback is rare
                fallback = box.element not in self.adm or (box.tries > 4 and rng.random() < 0.2)
                via = "vault" if fallback else "proxy"
                events.append((self.admit, box.element, via))
            elif box.state == "running":
                events.append((self._spawn_random, box.element))
                if box.next_pid > 5 and rng.random() < 0.35:
                    events.append((self.exit_sandbox, box.element))
        if self.solo:
            events.append((self._spawn_random, None))
        for client in self.clients:
            if client.alive:
                events.append(self._next_move(client))
                if rng.random() < 0.15:
                    events.append((self.kill, client))
        if not events:
            return False
        call, *args = rng.choice(events)
        call(*args)
        self.check()
        return True

    def _spawn_random(self, element):
        live = [c for c in self.clients if c.alive and c.sandbox == element]
        if len(live) < 2:
            rng = self.rng
            self.spawn(element, tagged=rng.random() > 0.25, nspid=rng.random() > 0.1)

    def _next_move(self, client):
        rng = self.rng
        refuse = rng.random() < FAULT_P
        if client.state == "new":
            return (self.take, client, rng.randint(1, 3))
        if client.state == "took":
            return (self.acquire, client, refuse)
        mint = client.fifo in self.proxy_of and rng.random() < 0.4
        if client.state == "acquired":
            return (self.release, client, refuse) if rng.random() < 0.5 else (self.finish_client, client, mint)
        return (self.give_back, client, rng.random() < 0.02, mint)

    def finish_client(self, client, mint=False):
        """`bga_release` whole: the release row, then the bytes back, nothing between them."""
        self.release(client)
        if client.alive:
            self.give_back(client, mint=mint)

    def end_build(self):
        """bst exits: every sandbox exits, a host wrapper finishes or dies."""
        for box in self.sandboxes.values():
            if box.state == "running":
                self.exit_sandbox(box.element)
            elif box.state == "admitting":
                box.state = "gave up"
        for client in self.clients:
            if client.alive:
                self._die(client)
        self.check()

    # -- shutdown -------------------------------------------------------------------------------

    def begin_shutdown(self):
        self.shutdown = pool.PoolShutdown(self.controller, self.broker, self.admission)
        HarnessThread(target=self.shutdown.stop, harness=self, name="shutdown", daemon=True).start()

    def stop(self, timeouts=(), fault=lambda actor: None):
        """`PoolShutdown.stop` scripted: a join on a worker in `timeouts` times out, `fault(actor)` lands at its sites."""
        self.begin_shutdown()
        shutdown = self.actors["shutdown"]
        while not shutdown.done:
            if shutdown.site == "join" and not shutdown.info["target"].done:
                if shutdown.info["target"].name in timeouts:
                    self.resume("shutdown", "timeout")
                    continue
                self.finish(shutdown.info["target"].name)
            self.resume("shutdown", fault(shutdown))

    def final_rows(self):
        with builtins.open(self.ledger, encoding="utf-8") as handle:
            return [row for row in map(json.loads, handle) if row.get("event") == "final"]

    def close(self):
        """The tracer's teardown, then every thread that outlived it runs to its exit."""
        self.check()
        self.after_close = True
        self.shutdown.close(self.vault, *self.proxies.values(), *self.adm.values())
        for actor in list(self.actors.values()):
            self.finish(actor.name)
        if self.pool_fds - self.closed:
            raise Violation(f"fds {sorted(self.pool_fds - self.closed)} never closed")


def walk(tmp_path, monkeypatch, seed, steps=300):
    """One seed: `steps` seeded steps, the build's end, stop under faults, close; checked throughout."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    harness = Harness(tmp_path, monkeypatch, seed=seed, solo=seed % 5 == 4, unproxied=("h.bst", "p.bst"))
    for _ in range(steps):
        harness.step()
    harness.end_build()
    for _ in range(harness.rng.randint(0, 20)):
        harness.step(world=False)
    harness.begin_shutdown()
    for _ in range(3000):
        if harness.actors["shutdown"].done:
            break
        harness.step(world=False)
    else:
        raise Stall(f"shutdown never finished: {harness.trace[-12:]}")
    harness.close()
    return harness
